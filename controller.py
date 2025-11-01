#!/usr/bin/python

import logging
from datetime import datetime
import time
import configparser

from typing import Dict, List, Tuple
from timeslot import SlotRecord
import math
import csv

from tsdbmgr import TsDbMgr
from pirinterface import PirInterface
from slotmgr import SlotMgr
from typing import List
from timeslot import SlotRecord
from twilio.rest import Client

class Controller:
    def __init__(self) -> None:
        logging.info("Entering...")
    
        self.m_config = configparser.ConfigParser()
        self.m_config.read('seniormonitor.config')

        logging.info("Config parameters are MonitorStartHour {} "\
                     " MonitorEndHour {} SlotDuration {} "\
                     " LoopSleepTime {}  "\
                     " TwilioAccountSid -{}- TwilioAuthCode -{}- "\
                     .format(self.m_config['DEFAULT']['MonitorStartHour'],\
                             self.m_config['DEFAULT']['MonitorEndHour'],\
                             self.m_config['DEFAULT']['SlotDuration'],\
                             self.m_config['DEFAULT']['LoopSleepTime'],\
                             self.m_config['DEFAULT']['TwilioAccountSid'],\
                             self.m_config['DEFAULT']['TwilioAuthCode']))

        
        self.m_loop_sleep = int(self.m_config['DEFAULT']['LoopSleepTime'])
#        self.m_loop_sleep = 5 #ashish
#        logging.info("ashish setting loop sleep to 5 seconds")
        self.m_twilioClient = self.getTwilioClient()        
        self.m_todayDateObj = datetime.now().date()
        self.m_tsDbMgr = TsDbMgr(self.m_todayDateObj)
        self.m_isTrainingMode = self.checkIsTrainingMode()
        self.m_slotMgr = SlotMgr()
        GPIO_PIN = 4
    
        self.m_referenceProfile: Dict[int, Dict[str, float]] = {}
        self.m_slotDurationSeconds = self.m_config['DEFAULT']['SlotDuration']
        self.m_lastCheckedSlotIndex: int = -1

        self.m_pirInterface = PirInterface(GPIO_PIN)

        logging.info("todayDateObj {} m_isTrainingMode {} ".\
                     format(self.m_todayDateObj.strftime("%Y%m%d"), self.m_isTrainingMode))
        
        
        
    def generate_daily_report(self, output_path: str = "rpt.csv") -> None:
        """
        Generate CSV report for the most recent completed day (yesterday),
        using up to the previous 5 days as reference.
        Columns:
        A: Time Interval (HH:MM-HH:MM)
        B: Slot Index
        C-G: Motion counts for last up-to-5 reference days (older->left, newer->right; blanks if fewer than 5)
        H: Sum (C..G)
        I: Mean (C..G)
        J: StdDev (C..G)  [sample std]
        K: Yesterday's motion count
        L: Z = (K - Mean) / Std  [Std floored at 0.5 for Z only]
        """
        # Get up to 6 files: <=5 refs + yesterday
        date_files = self.m_tsDbMgr.getDateToFileTupleList(maxNumFiles=6)
        if not date_files:
            logging.warning("No DB files found; skipping report generation.")
            return

        # Ascending by date (per TsDbMgr). The last one is 'yesterday'
        if len(date_files) == 1:
            # No reference days; still produce a one-day report
            ref_pairs: List[Tuple[datetime, str]] = []
            yday_pair: Tuple[datetime, str] = date_files[-1]
        else:
            yday_pair = date_files[-1]
            ref_pairs = date_files[:-1][-5:]  # up to 5 prior days

        # Labels for C..G from reference dates (older->left, newer->right)
        ref_labels = [d.strftime("%Y-%m-%d") for d, _ in ref_pairs]
        # Pad to exactly 5 columns (left-pad blanks if fewer)
        while len(ref_labels) < 5:
            ref_labels.insert(0, "")

        # Build slots for (refs + yesterday) and populate counts from DB files
        all_pairs = ref_pairs + [yday_pair]
        all_dates = [d for d, _ in all_pairs]
        dateSlotArrayList = self.m_slotMgr.prepareDateSlotArrayListForDateList(all_dates)
        self.m_tsDbMgr.populateReferenceDateSlotArrayList(all_pairs, dateSlotArrayList)
    
        if not dateSlotArrayList:
            logging.warning("No slot arrays produced; skipping report.")
            return

        # Yesterday is last in dateSlotArrayList
        yday_idx = len(dateSlotArrayList) - 1
        yday_date = yday_pair[0]
        yday_slots: List[SlotRecord] = dateSlotArrayList[yday_idx][1]
        if not yday_slots:
            logging.warning("Yesterday has zero slots; skipping report.")
            return

        # Header
        header = [
            "Time Interval",              # A
            "Slot Index",                 # B
            *(f"Ref {lbl}" if lbl else "Ref" for lbl in ref_labels),  # C..G
            "Sum (Ref)",                  # H
            "Mean (Ref)",                 # I
            "StdDev (Ref)",               # J
            yday_date.strftime("%Y-%m-%d"),  # K (label is yesterday's date)
            "Z = (K-Mean)/Std"           # L
        ]

        rows: List[List] = []
        ref_count = len(ref_pairs)  # <= 5
        
        for i in range(len(yday_slots)):
            # Interval from yesterday's slot bounds
            s = yday_slots[i]
            interval = f"{s.beginDateTimeObj.strftime('%H:%M')}-{s.endDateTimeObj.strftime('%H:%M')}"

            # Reference counts (keep chronological order consistent with ref_pairs)
            ref_counts_raw: List[int] = []
            for ref_day_idx in range(ref_count):
                ref_slot = dateSlotArrayList[ref_day_idx][1][i]
                ref_counts_raw.append(int(ref_slot.motionDetectedCounter))

            # Stats over available refs
            if ref_counts_raw:
                ref_sum = sum(ref_counts_raw)
                ref_mean = ref_sum / len(ref_counts_raw)
                if len(ref_counts_raw) > 1:
                    var = sum((c - ref_mean) ** 2 for c in ref_counts_raw) / (len(ref_counts_raw) - 1)
                    ref_std = math.sqrt(var)
                else:
                    ref_std = 0.0
            else:
                ref_sum = 0
                ref_mean = 0.0
                ref_std = 0.0

            # Yesterday (K)
            x_yday = int(s.motionDetectedCounter)

            # Z (with std floor ONLY for Z)
            std_eff = ref_std if ref_std > 0 else 0.5
            z = (x_yday - ref_mean) / std_eff

            # Exactly 5 reference columns (C..G): left-pad blanks if fewer
            padded_ref_counts = [""] * (5 - len(ref_counts_raw)) + ref_counts_raw

            rows.append([
                interval,            # A
                i,                   # B
                *padded_ref_counts,  # C..G
                ref_sum,             # H
                round(ref_mean, 3),  # I
                round(ref_std, 3),   # J
                x_yday,              # K
                round(z, 3)          # L
            ])

        try:
            with open(output_path, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)
            logging.info("Wrote report to %s", output_path)
        except Exception as e:
            logging.exception("Failed to write report %s: %s", output_path, e)


    def getTwilioClient(self):
        logging.info("getTwilioClient")
        twilioAccountSid = self.m_config['DEFAULT']['TwilioAccountSid']
        twilioAuthCode = self.m_config['DEFAULT']['TwilioAuthCode']
        logging.info("twilioAccountSid -{}-, twilioAuthCode --{}-"\
                     .format(twilioAccountSid, twilioAuthCode))
        #ashish
        twilioClient = Client(twilioAccountSid, twilioAuthCode)
        return twilioClient
        #return ""
    
    def makeAlarmCall(self):
        logging.info("makeAlarmCall")
        alarmMessage = self.m_config['DEFAULT']['AlarmMessage']
        callerPhoneNumber =  self.m_config['DEFAULT']['CallerPhoneNumber']
        receiverPhoneNumber = self.m_config['DEFAULT']['ReceiverPhoneNumber']
        twimlMessage = "<Response><Say> " + alarmMessage + "</Say> </Response>"
        logging.info("alarmMessage -{}- , receiverPhoneNumber -{}- , callerPhoneNumber -{}- "\
                     " twimlMessage -{}- "\
                     .format(alarmMessage, callerPhoneNumber, receiverPhoneNumber, twimlMessage))
        
#        call = twilioClient.calls.create(twiml=twimlMessage,to=receiverPhoneNumber,from_=callerPhoneNumber,)
#        logging.info(" call response {} ".format(call.sid))
        logging.info(" returning from makeAlarmCall ")

    

        
    def checkIsTrainingMode(self) -> bool:
        logging.info("Entering...")
        traningModeFileCount = 3
        allDbFiles = self.m_tsDbMgr.getDbFiles()
        if (len(allDbFiles) <= 3):
            logging.info("In Training Mode")
            return True
        logging.info("In Monitoring Mode")
        return False

    def hasDateChanged(self) -> bool:
        logging.info("Entering...")
        currentDate = datetime.now().date()
        logging.info("currentDate {} m_todayDateObj {} ".\
                     format(currentDate, self.m_todayDateObj))
        if currentDate > self.m_todayDateObj:
            logging.info("Date has changed")
            return True
        logging.info("Date has NOT changed")
        return False



    
    def dateChangeHouseKeeping(self):
        logging.info("Entering...")
        
        try:
            # Determine yesterday's date (the day that just finished)
            yday_date = datetime.now().date().replace(day=datetime.now().day - 1)
            # Generate dated report before rolling over
            report_filename = f"./db/rpt.{yday_date.strftime('%Y%m%d')}.csv"
            logging.info(f"Generating report for {yday_date} -> {report_filename}")
            self.generate_daily_report(output_path=report_filename)
        
        except Exception as e:
            logging.exception("generate_daily_report failed: %s", e)

        #  Roll to the new day        
        self.m_todayDateObj = datetime.now().date()
        oldIsTrainingMode = self.m_isTrainingMode
        self.m_isTrainingMode = self.checkIsTrainingMode()
        logging.info("oldIsTrainingMode {} m_isTrainingMode {} ".\
                     format(oldIsTrainingMode, self.m_isTrainingMode))
        self.m_tsDbMgr.initDbFileName(self.m_todayDateObj)
        logging.info("Leaving")


    def _find_current_slot_index(self, slotRecordArray: List[SlotRecord], now: datetime) -> int:
        logging.info("Entering...")
        # slots are contiguous and ordered
        for s in slotRecordArray:
            if s.beginDateTimeObj <= now < s.endDateTimeObj:
                return s.index
        # If we're past the last slot end, return last index
        if slotRecordArray and now >= slotRecordArray[-1].endDateTimeObj:
            return slotRecordArray[-1].index
        return -1

    def _check_slot_anomaly(self, slot_idx: int, slotRecordArray: List[SlotRecord]) -> bool:
        """
        Returns True if anomaly detected in the single slot just ended.
        """
        logging.info("Entering...")
        if slot_idx not in self.m_referenceProfile:
            return False
        ref = self.m_referenceProfile[slot_idx]
        x = slotRecordArray[slot_idx].motionDetectedCounter
        z = (x - ref['mean']) / ref['std']
        logging.info(f"[SlotCheck] idx={slot_idx} x={x} mean={ref['mean']:.2f} std={ref['std']:.2f} z={z:.2f}")
        k = 3.0
        if abs(z) >= k:
            self._raise_alarm(f"Anomalous activity in slot {slot_idx}: observed={x}, expected≈{ref['mean']:.1f} (z={z:.1f})")
            logging.info("Leaving")
            return True
        logging.info("Leaving")
        return False

    def _check_window_anomaly(self, end_idx: int, slotRecordArray: List[SlotRecord], window: int) -> bool:
        """
        Rolling window sum z-score over the last `window` slots ending at `end_idx`.
        """
        logging.info("Entering...")
        if end_idx < 0:
            return False
        start_idx = max(0, end_idx - window + 1)
        idxs = list(range(start_idx, end_idx + 1))

        # Need reference stats for all slots in window
        if any(i not in self.m_referenceProfile for i in idxs):
            return False

        x_sum = sum(slotRecordArray[i].motionDetectedCounter for i in idxs)
        mean_sum = sum(self.m_referenceProfile[i]['mean'] for i in idxs)
        # Assuming independence, variance adds
        std_sum = math.sqrt(sum((self.m_referenceProfile[i]['std'] ** 2) for i in idxs))
        if std_sum <= 0:
            return False

        z = (x_sum - mean_sum) / std_sum
        logging.info(f"[WindowCheck W={window}] {start_idx}-{end_idx} x_sum={x_sum} mean_sum={mean_sum:.2f} std_sum={std_sum:.2f} z={z:.2f}")
        k = 3.0
        if abs(z) >= k:
            self._raise_alarm(
                f"Anomalous activity over last {window} slots ({start_idx}-{end_idx}): "
                f"observed_sum={x_sum}, expected_sum≈{mean_sum:.1f} (z={z:.1f})"
            )
            logging.info("Leaving")
            return True
        logging.info("Leaving")
        return False

    def _raise_alarm(self, message: str) -> None:
        logging.info("Entering...")
        self.makeAlarmCall()
        logging.warning(f"[ALARM] {message}")


        
    def _compute_reference_profile(
            self,
            dateSlotArrayList: List[Tuple[datetime, List[SlotRecord]]],
            min_std: float = 0.5
    ) -> Dict[int, Dict[str, float]]:
        """
            Returns {slot_index: {'mean': float, 'std': float}} using the last N days provided.
        """
        logging.info("Entering...")
        if not dateSlotArrayList:
            return {}

        # Assume all days have the same number of slots and aligned indices
        num_slots = len(dateSlotArrayList[0][1])
        logging.debug(f"num_slots {num_slots}")
        profile: Dict[int, Dict[str, float]] = {}
    
        # For each slot index, gather the counts from each day
        for i in range(num_slots):
            samples: List[float] = []
            logging.debug("empty samples list")
            for idxDate, slots in dateSlotArrayList:
                logging.debug(f"outer idx {i} idxDate {idxDate} ")
                if i < len(slots):
                    slots[i].print()
                    samples.append(float(slots[i].motionDetectedCounter))
            if not samples:
                continue
            logging.info(f"sumSamples {sum(samples)} lenSamples {len(samples)}")
            mean_v = sum(samples) / len(samples)
            # sample std (N-1) if len>1 else 0
            if len(samples) > 1:
                var = sum((x - mean_v) ** 2 for x in samples) / (len(samples) - 1)
                std_v = math.sqrt(var)
            else:
                std_v = 0.0

            profile[i] = {
                'mean': mean_v,
                'std': max(std_v, min_std)  # floor to avoid zero
            }
        logging.info(f"profile ")
        for k,v in profile.items():
            logging.info(f"{k}:{v}")
        logging.info("Leaving")
        return profile


    def prepareReferenceData(self) -> None:
        logging.info("Entering...")
        dateToFileTupleList = self.m_tsDbMgr.getDateToFileTupleList()
        logging.info(f"dateToFileTupleList {dateToFileTupleList}")

        if not dateToFileTupleList:
            logging.warning("No historical DB files found; reference profile will be empty.")
            self.m_referenceProfile = {}
            return

        dateList = [t[0] for t in dateToFileTupleList]
        logging.info(f"dateList {dateList}")

        # Build (date, [SlotRecord]) structure for the reference dates
        dateSlotArrayList = self.m_slotMgr.prepareDateSlotArrayListForDateList(dateList)
        # Populate motion counts from DB files into those structures
        logging.info("Got dateSlotArrayList  ")
        self.m_tsDbMgr.populateReferenceDateSlotArrayList(dateToFileTupleList, dateSlotArrayList)
        logging.info("done with populateReferenceDateSlotArrayList ")
        # Build a per-slot reference profile from the last 5 days
        self.m_referenceProfile = self._compute_reference_profile(dateSlotArrayList)
        logging.info(f"Built reference profile for {len(self.m_referenceProfile)} slots.")
        logging.info("Leaving")
        
    def updateMotionDetection(self, slotRecordArray: List[SlotRecord]) -> None:
        logging.info("Entering...")
        currentDateTime = datetime.now()
        logging.info(f" updateMotionDetection currentDateTime {currentDateTime} ")
        self.m_tsDbMgr.insertTimestampInDb(currentDateTime)        
        self.m_slotMgr.updateSlotRecordArray(slotRecordArray, currentDateTime)
        logging.info("Leaving")
        
    def run(self) -> None:
        logging.info("Entering...")
        # Build reference profile from last 5 days
        self.prepareReferenceData()
        logging.info("back from  prepareReferenceData...")
        # Prepare today's slots
        todayDateStr = datetime.today().strftime('%Y%m%d')
        todayDate = datetime.strptime(todayDateStr,'%Y%m%d')
        slotRecordArray = self.m_slotMgr.prepareSlotArrayForDate(todayDate)
        logging.info("Going into loop")
        # Initialize boundary tracking
        self.m_lastCheckedSlotIndex = -1


        while True:
            logging.info(f"Going to sleep {self.m_loop_sleep}")
            time.sleep(self.m_loop_sleep)
            logging.info("Waking up")
            
            if self.hasDateChanged():
                logging.info("Date has changed")
                self.dateChangeHouseKeeping()
                # Rebuild reference profile (it shifts to last 5 days)
                self.prepareReferenceData()
                # New day slots
                todayDateStr = datetime.today().strftime('%Y%m%d')
                todayDate = datetime.strptime(todayDateStr,'%Y%m%d')
                slotRecordArray = self.m_slotMgr.prepareSlotArrayForDate(todayDate)
                self.m_lastCheckedSlotIndex = -1

            logging.info("Continuing after any date change processing")
            currentDateTimeObj = datetime.today().replace(microsecond=0)

            # Update on motion
            if self.m_pirInterface.isMotionDetected():
                self.updateMotionDetection(slotRecordArray)

            if self.m_isTrainingMode :
                logging.info("Training mode looping back")
                continue;
            # Check slot boundary: if we've entered a new slot, it means the previous one just ended
            current_idx = self._find_current_slot_index(slotRecordArray, currentDateTimeObj)
            logging.info(f"current slot index {current_idx}  lastCheckedSlotIndex {self.m_lastCheckedSlotIndex}")
            # When current_idx increases, the (current_idx - 1) slot ended
            if current_idx != -1 and current_idx != self.m_lastCheckedSlotIndex:
                just_ended_idx = current_idx - 1
                logging.info(f"just_ended_idx {just_ended_idx}")
                if just_ended_idx >= 0:
                    # Slot check
                    self._check_slot_anomaly(just_ended_idx, slotRecordArray)
                    # Window checks (optional)
                    for w in (2, 4):
                        self._check_window_anomaly(just_ended_idx, slotRecordArray, w)
                self.m_lastCheckedSlotIndex = current_idx
                logging.info(f"lastCheckedSlotIndex {self.m_lastCheckedSlotIndex}")

