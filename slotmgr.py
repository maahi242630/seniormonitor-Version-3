#!/usr/bin/python



import datetime
import logging
from timeslot import  SlotRecord, SlotHelper
from typing import List, Tuple


class SlotMgr:
    def __init__(self):
        logging.info("Entering...")
        self.m_slotDuration = datetime.timedelta(minutes=30)
        
    def prepareSlotArrayForDate(self, slotDateTime: datetime.datetime) -> List[SlotRecord]:
        logging.info("Entering...")
        logging.info(f"Preparing slot array for: {slotDateTime}")
        slotRecordArray = []
        
        slotDateStr = slotDateTime.strftime('%Y%m%d')
        beginDateTimeStr = slotDateStr + "0000"
        beginDateTimeObj = datetime.datetime.strptime(beginDateTimeStr, "%Y%m%d%H%M")
        endDateTimeObj = beginDateTimeObj + datetime.timedelta(days=1)
        
        logging.info(
            f"beginDateTimeObj: {beginDateTimeObj}, endDateTimeObj: {endDateTimeObj}, "
            f"slotDuration: {self.m_slotDuration}"
        )
        
        index = 0
        tempDateTimeObj = beginDateTimeObj
        
        while tempDateTimeObj < endDateTimeObj:
            slotBegin = tempDateTimeObj
            slotEnd = tempDateTimeObj + self.m_slotDuration
            slotRecord = SlotRecord(slotBegin, slotEnd, index)
            
            logging.debug(
                f"Slot {index}: {slotBegin} - {slotEnd}, motionDetectedCounter: "
                f"{slotRecord.motionDetectedCounter}, validSlot: {slotRecord.validSlot}"
            )
            
            slotRecordArray.append(slotRecord)
            tempDateTimeObj = slotEnd
            index += 1
            
        logging.info("Completed prepareSlotArrayForDate")
        return slotRecordArray
        
    def prepareDateSlotArrayListForDateList(
            self, dateList: List[datetime.datetime]
    ) -> List[Tuple[datetime.datetime, List[SlotRecord]]]:
        logging.info("Entering...")
        dateSlotArrayList = []
        
        for date in dateList:
            slotRecordArray = self.prepareSlotArrayForDate(date)
            dateSlotArrayList.append((date, slotRecordArray))
            
        logging.info("Created dateSlotArrayList:")
 #       SlotHelper.logDateSlotArrayList(dateSlotArrayList)
            
        return dateSlotArrayList
        
                
    def updateSlotRecordArray(self, slotRecordArray, currentDateTime: datetime.datetime):
        """
                    Updates the slotRecordArray by incrementing the motionDetectedCounter
                    for the SlotRecord that contains the currentDateTime.
                    
                    Args:
                    slotRecordArray (List[SlotRecord]): The list of SlotRecord objects.
                    currentDateTime (datetime.datetime): The datetime of detected motion.
                    """
        logging.info("Entering...")
        for slotRecord in slotRecordArray:
            if slotRecord.beginDateTimeObj <= currentDateTime < slotRecord.endDateTimeObj:
                slotRecord.motionDetectedCounter += 1
                logging.info(
                    f"Updated SlotRecord index={slotRecord.index}: "
                    f"motionDetectedCounter={slotRecord.motionDetectedCounter}"
                )
                return  # Exit after updating the matching slot
            
        logging.warning(f"No slot found for currentDateTime: {currentDateTime}")

