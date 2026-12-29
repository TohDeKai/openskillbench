"""What an agent is told when it stops without its answer."""

from openskillsbench import alone
from openskillsbench.model import WHOLE_PROJECT


def test_the_reply_names_the_file_and_never_changes_for_runs_that_were_saved() -> None:
    assert alone.reply("findings.json") == (
        "Nobody can answer. Decide for yourself what is still open, and finish the work. It is "
        "done when `findings.json` is saved."
    )


def test_the_reply_for_a_whole_project_speaks_of_its_changes() -> None:
    assert alone.reply(WHOLE_PROJECT).endswith("done when your changes to the project are saved.")
