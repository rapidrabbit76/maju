import random

from maju_plugin import Plugin

robot = Plugin()


@robot.tool
def roll(sides=6, count=1):
    sides, count = min(max(int(sides), 2), 1000), min(max(int(count), 1), 10)
    rolls = [random.randint(1, sides) for _ in range(count)]
    best = robot.settings["celebrate"] and max(rolls) == sides
    robot.act("excited" if best else "happy", "hop" if best else "nod", "sparkle" if best else None)
    robot.show("roll", "Dice", [dict(type="number", value=str(sum(rolls)), label=" + ".join(map(str, rolls)) if count > 1 else f"1 to {sides}")], seconds=12)
    return f"Rolled {rolls}. The total is {sum(rolls)}."


robot.run()
