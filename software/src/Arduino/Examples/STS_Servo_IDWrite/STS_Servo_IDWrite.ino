#include <SCServo.h>

int LEDpin = 18;
SMS_STS sms_sts;

void setup()
{
  pinMode(LEDpin, OUTPUT);
  // ESP32 Serial configuration (Baud, Mode, RX, TX)
  Serial1.begin(1000000, SERIAL_8N1, 13, 14, false); 
  sms_sts.pSerial = &Serial1;
  delay(1000);
  
  digitalWrite(LEDpin, LOW);
  
  sms_sts.unLockEprom(1);               // Open EPROM save functions for ID 1
  sms_sts.writeByte(1, SMS_STS_ID, 16); // Instantly changes ID from 1 to 15
  sms_sts.LockEprom(16);                // Direct lock to the new ID 15

  digitalWrite(LEDpin, HIGH);
}

void loop()
{

}
