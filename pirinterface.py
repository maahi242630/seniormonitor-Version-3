#!/usr/bin/python

import logging
import random
# Uncomment these for real hardware usage
# import RPi.GPIO as GPIO



class PirInterface:
    """
    PIR Interface to detect motion using GPIO or simulate motion in dev environments.
    
    Args:
        gpioPin (int): GPIO pin number connected to the PIR sensor.
        simulate (bool): If True, simulates motion detection randomly.
    """
    def __init__(self, gpioPin: int, simulate: bool = False):
        logging.info("Entering...")
        self.m_gpioPin = gpioPin
        self.simulate = simulate

        if not self.simulate:
            try:
                # For gpiozero
                # For RPi.GPIO
                import RPi.GPIO as GPIO
                GPIO.setmode(GPIO.BCM)
                GPIO.setup(self.m_gpioPin, GPIO.IN)
                self.GPIO = GPIO
                logging.info("PIR sensor initialized on GPIO pin {}".format(gpioPin))
            except Exception as e:
                logging.error("Failed to initialize PIR sensor: {}".format(e))
                self.simulate = True

    def isMotionDetected(self) -> bool:
        logging.info("Entering...")
        if self.simulate:
            # Simulated mode
            randomNumber = random.randint(1, 3)
            motion = (randomNumber % 3 == 0)
        else:
            # Uncomment based on the library you use
            motion = self.GPIO.input(self.m_gpioPin) == self.GPIO.HIGH
#            motion = False
        if motion:
            logging.info("**************Motion Detected")
        else:
            logging.info("No Motion Detected")

        return motion

