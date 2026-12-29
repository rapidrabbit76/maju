from maju_plugin import Plugin

robot = Plugin()


@robot.change("speech")
def read(text, **more):
    for pair in robot.settings["words"].split(","):
        written, _, read_as = pair.partition("=")
        if written.strip() and read_as.strip():
            text = text.replace(written.strip(), read_as.strip())
    return text


robot.run()
