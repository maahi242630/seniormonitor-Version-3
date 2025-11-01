#!/usr/bin/python

import datetime 
import logging
from datetime import datetime
from typing import List, Tuple

class SlotRecord:
    """
    Represents a time slot during which motion detection is tracked.
    
    Attributes:
        index (int): The slot index.
        beginDateTimeObj (datetime): Start datetime of the slot.
        endDateTimeObj (datetime): End datetime of the slot.
        motionDetectedCounter (int): Number of motion events detected.
        validSlot (bool): Flag indicating if the slot is valid.
    """
    def __init__(self, beginDateTimeObj: datetime, endDateTimeObj: datetime, index: int):
        self.index = index
        self.beginDateTimeObj = beginDateTimeObj
        self.endDateTimeObj = endDateTimeObj
        self.motionDetectedCounter = 0
        self.validSlot = True

    def __str__(self) -> str:
        return (
            f"sr index {self.index} "
            f"beginDateTimeObj {self.beginDateTimeObj} "
            f"endDateTimeObj {self.endDateTimeObj} "
            f"motionDetectedCounter {self.motionDetectedCounter}"
        )

    def print(self):
        logging.info(str(self))
        

class SlotHelper:
    @staticmethod
    def logDateSlotArrayList(dateSlotArrayList: List[Tuple[datetime, List[SlotRecord]]]) -> None:    
        logging.info("logDateSlotArrayList Entered....")
        for index, (dateTime, slotArray) in enumerate(dateSlotArrayList):
            logging.info("===================================")
            logging.info(f"index {index} dateTime {dateTime}  ----")
            SlotHelper.logSlotArray(slotArray)
        
    @staticmethod
    def logSlotArray(slotArray):
        logging.info("logSlotArray Entered....")
        for sIdx, slot in enumerate(slotArray):
            logging.debug(f"sIdx {sIdx} slot {str(slot)}")


