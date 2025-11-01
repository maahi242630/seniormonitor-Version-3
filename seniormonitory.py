#!/usr/bin/python
import sys
import logging
import os

from controller import Controller

def main():

    logging.basicConfig(filename='log/seniormonitor.log', \
                        format = '[%(asctime)s %(filename)s %(funcName)s %(lineno)d] %(message)s',\
                        level=logging.INFO)
    
    logging.info("Creating controller driver")
    controller = Controller()
    controller.run()
    return

if __name__ == "__main__":
    exit(main())







