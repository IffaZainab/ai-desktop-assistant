"""Things the assistant says by itself (without being asked): battery warnings."""
import psutil

from core import config


class Monitor:
    """Call check() every 30 seconds or so. Each warning is given only once."""

    def __init__(self):
        self.low = False
        self.critical = False
        self.full = False

    def check(self) -> list:
        battery = psutil.sensors_battery()
        if battery is None:                       # desktop computer
            return []
        percent = round(battery.percent)
        low = getattr(config, "BATTERY_LOW", 20)
        critical = getattr(config, "BATTERY_CRITICAL", 10)
        messages = []
        if battery.power_plugged:
            self.low = self.critical = False
            if percent >= 100 and not self.full:
                self.full = True
                messages.append("The battery is fully charged. You can unplug the charger.")
            elif percent < 95:
                self.full = False
        else:
            self.full = False
            if percent <= critical and not self.critical:
                self.critical = self.low = True
                messages.append(f"The battery is critically low, {percent} percent. Please plug in the charger now.")
            elif percent <= low and not self.low:
                self.low = True
                messages.append(f"The battery is low, {percent} percent. Please plug in the charger.")
        return messages