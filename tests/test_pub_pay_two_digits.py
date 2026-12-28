"""The pub's YOU PAY?- shows only the two characters it reads."""
import pygame
from play_driver import PlaySession

from py_exodus.autoplay import batch
from py_exodus.screens.vendor_dialog import start_vendor_dialog


def test_a_third_digit_at_you_pay_is_not_shown(pygame_setup):
    party = batch.build_party()
    party.x, party.y = 46, 19
    member = party.members[0]
    member.gold = 5000
    ps = PlaySession()
    ps.start(party=party, map_id=0)
    log = ps.screen.text_log
    pub = next(v for v in ps.screen.asset_mgr.vendors.values()
               if (v.vendor_type or "").upper() == "TAVERNINFO")
    start_vendor_dialog(pub, member, log, screen=ps.screen)
    for ch in "100":
        ps.sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, unicode=ch))
    assert log.input_buffer == "10"
    ps.press("RETURN")
    assert member.gold == 4990
    assert not any("YOU PAY?- 100" in str(m) for m in log.history)


def test_other_typed_prompts_take_any_length(pygame_setup):
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    log.prompt("How many?-", single_char=False)
    for ch in "1234":
        log.handle_char(ch)
    assert log.input_buffer == "1234"
