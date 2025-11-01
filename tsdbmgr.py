#!/usr/bin/python
from datetime import datetime
from datetime import date
from timeslot import SlotHelper, SlotRecord
import glob
import logging
import os
import sys
import time
import re
from typing import List, Tuple

class TsDbMgr:
    def __init__(self, todayDateObj: date) -> None:
        logging.info("Entering...")
        if isinstance(todayDateObj, datetime):
            todayDateObj = todayDateObj.date()
        
        self.m_todayDateObj: date = todayDateObj 
        self.m_dbDir: str = "./db"
        if not os.path.exists(self.m_dbDir):
            os.makedirs(self.m_dbDir)

        # Set current file based on today's date  
        self.m_currentDbFileName: str = self._filename_for_date(self.m_todayDateObj)
        logging.info("todayDateObj {} currentDbFile {}".\
                     format(self.m_todayDateObj.strftime("%Y%m%d"), \
                            self.m_currentDbFileName))
        
    def _filename_for_date(self, d: date) -> str:
        logging.info("Entering...")
        """Return full path for a given date's DB file."""
        return os.path.join(self.m_dbDir, f"tsdb.{d.strftime('%Y%m%d')}.db")
        
    def initDbFileName(self, todayDateObj: date) -> None:
        # Normalize to date
        logging.info("Entering...")
        if isinstance(todayDateObj, datetime):
            todayDateObj = todayDateObj.date()
            
        self.m_todayDateObj = todayDateObj
        # Ensure dir exists
        if not os.path.exists(self.m_dbDir):
            os.makedirs(self.m_dbDir)
        self.m_currentDbFileName = self._filename_for_date(self.m_todayDateObj)
        logging.info(
            "initDbFileName -> todayDateObj %s currentDbFile %s",
            self.m_todayDateObj.strftime("%Y%m%d"),
            self.m_currentDbFileName,
        )
               
        
    def getDbFiles(self) -> List[str]:
        logging.info("Entering...")
        allFiles: List[str] = glob.glob(os.path.join(self.m_dbDir, 'tsdb*db'))
        logging.info("allFiles {}".format(allFiles))
        return allFiles

    def getDbFilesFromDbLatestFirst(self, maxNumFiles: int = 5) -> List[str]:
        logging.info("Entering...")
        allFiles: List[str] = self.getDbFiles()
        filesWithTime: List[Tuple[str, float]] = [(file, os.path.getmtime(file)) for file in allFiles]
        logging.debug("filesWithTime %s", filesWithTime)
        latestFilesWithTime = sorted(filesWithTime, key=lambda x: x[1], reverse=True)[:maxNumFiles]
        logging.info("latestFilesWithTime %s", latestFilesWithTime)
        latestFiles: List[str] = [t[0] for t in latestFilesWithTime]
        logging.info("latestFiles %s", latestFiles)
        return latestFiles
    
    def getDateToFileTupleList(self, maxNumFiles: int = 5) -> List[Tuple[datetime, str]]:
        logging.info("Entering...")
        latestFiles: List[str] = self.getDbFilesFromDbLatestFirst(maxNumFiles)
        dateToFileTupleList: List[Tuple[datetime, str]] = []
        for fileName in latestFiles:
            # Use regex to find the date pattern (YYYYMMDD) in the filename
            match = re.search(r'\d{8}', fileName) 
            if match:
                # Extract the matched date string
                dateString = match.group()
                dateObject = datetime.strptime(dateString, "%Y%m%d")
                dateToFileTupleList.append((dateObject, fileName))

        sortedDateToFileTupleList \
            = sorted(dateToFileTupleList, key=lambda x: x[0], reverse = False)
        logging.info(f"sortedDateToFileTupleList {sortedDateToFileTupleList} ")
        return sortedDateToFileTupleList


    def insertTimestampInDb(self, inDateTimeObj: datetime) -> None:
        """
        Append timestamp to the file that corresponds to the *date of the timestamp*.
        This guarantees late-night / historical writes go to the correct day's file.
        """
        logging.info("Entering...")
        ts_date: date = inDateTimeObj.date()
        target_file = self._filename_for_date(ts_date)

        # Keep internal "current" pointers coherent (optional but helps logging/ops)
        if ts_date != self.m_todayDateObj or target_file != self.m_currentDbFileName:
            self.m_todayDateObj = ts_date
            self.m_currentDbFileName = target_file
            # Ensure dir exists
            if not os.path.exists(self.m_dbDir):
                os.makedirs(self.m_dbDir)
            logging.info(
                "Rotated DB target -> todayDateObj %s currentDbFile %s",
                self.m_todayDateObj.strftime("%Y%m%d"),
                self.m_currentDbFileName,
            )

        with open(target_file, "a") as file:
            file.write(inDateTimeObj.strftime("%Y-%m-%d-%H:%M:%S") + "\n")


    def readTimeStamps(self, filename: str) -> List[datetime]:
        logging.info("Entering...")
        with open(filename, 'r') as file:
            lines: List[str] = file.readlines()
            # Convert each line to datetime object
            return [datetime.strptime(line.strip(), "%Y-%m-%d-%H:%M:%S") for line in lines]

    def updateMotionCounters(self, timestamps: List[datetime], dateSlotArrayList: List[SlotRecord]) -> None:
        logging.info("Entering...")
        for ts in timestamps:
            for slot in dateSlotArrayList:
                if slot.beginDateTimeObj <= ts < slot.endDateTimeObj:
                    slot.motionDetectedCounter += 1
        
    def populateSlotArrayListFromDbFiles(self, dbFileName: str, slotArrayList: List[SlotRecord]) -> None:
        logging.info("Entering...")
        timestamps: List[datetime] = self.readTimeStamps(dbFileName)
        self.updateMotionCounters(timestamps, slotArrayList)
        

    def populateReferenceDateSlotArrayList(
        self,
        dateToFileTupleList: List[Tuple[datetime, str]],
        dateSlotArrayList: List[Tuple[datetime, List[SlotRecord]]],
    ) -> None:
        logging.info("Entering...")
        logging.info(
            "Lengths dateToFileTupleList %d dateSlotArrayList %d",
            len(dateToFileTupleList),
            len(dateSlotArrayList),
        )
        index: int = 0
        while index < len(dateSlotArrayList):
            dbFileDate = dateToFileTupleList[index][0]
            dbFileName = dateToFileTupleList[index][1]
            dateIndex = dateSlotArrayList[index][0]
            slotArrayList = dateSlotArrayList[index][1]

            self.populateSlotArrayListFromDbFiles(dbFileName, slotArrayList)

            logging.info(
                "index %d date %s dbFileDate %s file %s slotArrayList ---",
                index,
                dateIndex,
                dbFileDate,
                dbFileName,
            )
            SlotHelper.logSlotArray(slotArrayList)

            index += 1



    def print(self):
        logging.info("Printing tsdbmgr ")

