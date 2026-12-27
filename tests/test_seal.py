from five_factor import seal
from five_factor.config import changed


def test_ledger_notices_changes_after_the_test_was_opened(config, tmp_path):
    ledger = tmp_path / "ledger.json"
    assert seal.open_test(config, ledger)["first_system_tested"]
    assert seal.open_test(config, ledger)["systems_tested"] == 1  # running again is harmless
    tuned = seal.open_test(changed(config, decision__entry=0.5), ledger)
    assert not tuned["first_system_tested"]
    assert tuned["systems_tested"] == 2
