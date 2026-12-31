"""
Subscribers: what a sensor's readings are handed to besides the database (SPEC 5.3).

Each .py file in this folder is one plugin, such as an upload to Weather
Underground. Every reading the database emits is handed to each plugin that is
switched on, in order, in that plugin's own thread, so a slow or failing one
never holds up recording or the others. subscriber.py loads them by name and
reads each one's own <name>.output_plugin.ini and .creds files.

A plugin provides:

    NAME = "short-name"
    SETTINGS = (Setting("station_id", "Station ID"),            # what its pagelet edits
                Setting("password", "Password", secret=True))   # a secret goes to .creds
    def enabled(cfg) -> bool          # is it switched on, with what it needs?
    def send(cfg, reading) -> None    # called once per reading, one at a time

and may provide:

    MODES = ("push",)                         # the default; uploads are handed each reading
    def sending(cfg) -> bool                  # "are you sending?"; enabled(cfg) if left out
    def questions(cfg, ask) -> list[str]      # anything to put to the owner; ask(name) is
                                              # another subscriber's answer to "are you sending?"

Setting is cc0ac.subscriber.Setting.
"""
