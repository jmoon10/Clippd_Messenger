import schedule
import time

from messenger import send_update

schedule.every(5).seconds.do(send_update)

while True:
    schedule.run_pending()
    time.sleep(1)