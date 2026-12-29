import threading
import time

from maju_plugin import Plugin, RobotError

robot = Plugin()
session = {"end": 0.0, "length": 1.0}
wake = threading.Event()


def seconds_left():
    return max(session["end"] - time.time(), 0)


def draw():
    seconds = seconds_left()
    robot.show("timer", "Focus", [
        dict(type="number", value=f"{int(seconds // 60)}:{int(seconds % 60):02}", label="left"),
        dict(type="progress", value=min(round(100 - 100 * seconds / session["length"]), 99), label="done")])


@robot.tool
def start(minutes=None):
    length = min(max(float(minutes or robot.settings["minutes"]), 1), 180) * 60
    session.update(length=length, end=time.time() + length)
    wake.set()
    return f"Started. It ends in {length / 60:g} minutes."


@robot.tool
def stop():
    if not seconds_left():
        return "No session is running."
    session["end"] = 0.0
    wake.set()
    return "Stopped."


@robot.tool
def left():
    seconds = seconds_left()
    return f"{seconds / 60:.0f} minutes left." if seconds else "No session is running."


@robot.on("pet")
def show_again(event):
    if seconds_left():
        draw()


@robot.background
def clock():
    while True:
        wake.wait()
        wake.clear()
        try:
            while seconds_left():
                draw()
                # A new start or a stop ends the wait early.
                if wake.wait(min(seconds_left(), 15)):
                    break
            if wake.is_set():
                continue
            robot.close("timer")
            if not session["end"] or wake.is_set():
                continue
            robot.act("happy", "hop")
            robot.say(robot.settings["message"])
        except RobotError as e:
            robot.log("The robot said no:", e)


robot.run()
