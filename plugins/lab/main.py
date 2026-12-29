import time
from collections import Counter


def setup(robot):
    brain, counts = robot.brain, Counter()

    # Wrap any function of the robot. `original` is the function as it was.
    @robot.patch(brain, "react")
    async def react(original, mood=None, move=None):
        if robot.settings["calm"] and move not in (None, "none"):
            move = "nod"
        if mood or move:
            counts[f"{mood or '-'} / {move or '-'}"] += 1
        return await original(mood, move)

    # A tool with the name of a built-in one takes its place.
    @robot.tool("robot_diary", "What the robot has expressed since the Lab plugin was switched on.")
    async def diary():
        return dict(counts.most_common(10)) or "Nothing yet."

    # The page in web/ asks for this.
    @robot.message("counts")
    def send_counts(data):
        if data == "clear":
            counts.clear()
        body = brain.body.snapshot()
        return dict(counts=counts.most_common(12), state=body["state"], time=time.strftime("%H:%M:%S"))

    robot.page("Lab", "page.js")
    robot.log("Lab is ready")
