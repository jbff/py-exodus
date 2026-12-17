# The hands: what the old autoplay knew

2026-12-16. The new hands of Autoplay 2.0 (`py_exodus/hands/`) were built for
their first stage, on foot in towns and over Sosaria up to Lord British, with
the old autoplay's files shut. Then those were opened. This is what they had
learned the hard way, and what the hands do in the same spot, tried in the game.

Verdicts: **works** (and the test that shows it), **planner** (the node or rule
of the 2.0 design it belongs to), **later stage** (of the hands), **not needed**,
**decided**
(at the end). Nothing had to be fixed. Old functions are in `controller.py`
unless another file is named. Tests are in `tests/test_hands_go.py` (go),
`test_hands_lord_british.py` (british), `test_hands_route.py` (route),
`test_hands_command.py` (command) and `test_hands_eyes.py` (eyes).

## Towns

| The old code deals with | The hands | Verdict |
|---|---|---|
| A crowd in the way: Grey's guild behind its pub, Fawn's grocer behind four thieves. It walked out and in again for ever (`_town_step_patient`, 013dd8a) | Go round, or wait 8 turns, then "in the way". 100 walks each: to Grey's guild 91 at the first order, 9 at the second to fourth; to Fawn's grocer all at the first | works: go `test_through_a_crowd_that_moves` |
| The same order again after "in the way" in a crowd (it waited up to 40 turns) | The hands stop; someone must order again | planner: a failed way rests, then is tried again |
| Leaving by the nearest edge, one step past row or column 63 (`_walk_out_of_town`) | The same | works: go `test_out_of_a_town`, route `test_where_the_game_lets_a_party_out_of_a_town` |
| In and out of a town because the errand changed at the gate (0442fe7, town 12) | One order at a time | planner: an errand that has set out is finished |
| Keeping to paths rather than grass (`nav.find_2d_step`, `prefer_paths`) | The shortest way | not needed: a step costs a turn on either |
| A town is as new at each visit | People's places are forgotten, opened doors are locked again | works: british `test_outside_the_castle_it_forgets_where_he_was`, route `test_lord_britishs_oracle_is_known_once_its_door_is_open_and_it_is_seen` |
| Dawn's gate is there only at two new moons (`_portal_dest`) | E twice, then "shut" | planner: waiting for Dawn is a way with a named end. Works as far as the hands go: british `test_the_gate_stays_shut` |
| Keepers who walk along the counter, a counter square that is taken or a dead end (`_shop_spot`, b503ca6, c1ff750) | No counters yet | later stage: 2, a day in town |
| Resting, paid heals, buying, selling, gold passed over | Not yet | later stage: 2 |

## People and guards

| The old code deals with | The hands | Verdict |
|---|---|---|
| People who never move are walls to it, read from the map's data | They can't be told apart by looking. Each costs up to 8 turns, once a trip | works: go `test_the_long_way_round_is_taken_if_they_never_do` |
| Two people by turns in the way; routes that swap (8126b19) | It keeps its route, and waits rather than go where it saw someone stand | works: go `test_two_people_changing_places_do_not_make_it_dance` |
| Keeping out of reach of hostile people (`_town_danger_parts`, 48d3ed3), yet going past one when there is no other way (3a40b84) | A square beside someone hostile counts as ten; it is no wall | works: go `test_a_monster_by_its_looks_is_given_room`, route `test_wary_squares_are_walked_around_when_it_is_under_ten_steps_more` |
| Those who look peaceful and attack (Grey's thief, merchants in Devil Guard, Death Gulch and Dawn), read from the map's data | Taken for peaceful until they turn, as a player would | later stage: 7, when the notebook can tell the hands |
| Guards hunt after a town fight: drop everything, bribe, or walk out (`_flee_town`, `_hold_pocket`) | The order goes on. Eight guards killed the test party within 12 keys | planner: "Under fire" and "Shut in". Bribing, the way out of "Shut in", comes with the town commands of stage 2 |
| Shut in by one who follows and never steps aside (`_disc_released`, 9b79742; it starved over 22,000 turns) | 8 turns, then "in the way" | planner: "Shut in" (wait, bribe, fight); bribing comes with the town commands of stage 2. british `test_shut_in_by_a_guard_it_says_so` |
| Never a fight in a town | The hands have no attack | planner: "engage" and "fight", with the user's rule on town fights |

## Doors

| The old code deals with | The hands | Verdict |
|---|---|---|
| Unlocking a door on the way, east or west only (`_step_or_unlock`) | A locked door is a wall; one seen open is a way | later stage: 2, as a step of Go (design, 3.2). Two shops in Death Gulch and Lord British's oracle can't be walked to without it; Ambrosia needs it too, and those who talk behind doors |
| Routes through doors only with a key in hand | Always without | later stage: 2, with the doors |

## Sosaria

| The old code deals with | The hands | Verdict |
|---|---|---|
| In and out of a pirate's fire near a gate until it starved (`_lane_guard`, `_threat_escape`, `_last_steps_into_town`, 2eacc2d, df1f4b9, 1d0d365) | It walks on by the shortest way | works: go `test_a_pirate_by_the_road_does_not_turn_it_back`, at four of the old places |
| On the gate under fire: stepped off instead of going in | E is the next key | works: british `test_under_a_pirates_fire_it_goes_in` |
| A dragon that follows and breathes fire (`_outrun_or_engage`, 77a40b5) | It walks on, and fights when caught | works: go `test_a_dragon_that_follows_does_not_turn_it_back` |
| Whether to dodge, run to a town, or fight (`_flee_plan`, `threats.foot_escape`) | Never asked | planner: "Under fire" (move on, step out, engage) |
| Routes round firing lanes and a squid's reach (`_monster_avoid`, `threats.compute_threats`) | Only the eight squares round a monster cost more. A pirate's or dragon's shot reaches three | decided, 1 |
| Pinned beside a sea monster on a narrow shore for up to 2,500 turns (4442597) | It walks past | works: go `test_a_sea_monster_beside_a_narrow_shore_does_not_shut_it` |
| A monster on the square it wants (Castle British's gate) | It goes up to it; the fight clears it | works: british `test_a_monster_stands_on_the_castles_gate` |
| Walking into an open moongate by accident | Round it, if it is in sight | works: go `test_round_a_moongate` |
| Thrown far off its route (`_off_route`) | A new route, or "no way" from an island | works: go `test_a_moongate_that_opens_underfoot` |
| Taking a moongate on purpose, and waiting for it (`_drive_gate`, 6ef1fb3) | Not yet | later stage: 5, ships and moongates |
| A step the game refuses again and again (171c905, 375ef4d) | 30 turns, then "no headway" | works: go `test_a_step_the_game_refuses_is_not_tried_for_ever` |
| No way there on foot: an island, Death Gulch's shore | "No way", at once | works: go `test_where_no_way_leads_it_fails_at_once` |
| The way over the map's edge | Taken when shorter | works: go `test_over_the_edge_of_sosaria` |
| Lava only when every living member has the Mark of Fire, force fields only with the Mark of Force (cf3d4d0) | Lava counts as ten steps; a field is a wall | works, as designed: route `test_lava_is_crossed_only_when_it_saves_ten_steps`, `test_a_force_field_is_a_wall`. Fields open at stage 6 |
| On horseback | It reaches Lord British mounted, and stays mounted | works: british `test_on_horseback` |
| Waiting for people on horseback | 8 turns, as on foot. 97 of 100 mounted parties reached him, against 100 on foot | decided, 3 |
| Where to patrol, hunt and look for pirates (`_grind_local`, `_hunt_target_for`) | Never asked | planner: the hunt, with stage 3 |
| Whirlpools, boarding, landing, wind, captures, cannons | Not yet | later stage: 5 |

## Lord British's castle

| The old code deals with | The hands | Verdict |
|---|---|---|
| Asking again for one he will not raise, such as at level 5 without the Mark of Kings (870f2be, 7c24c5c) | Only those he would raise; two askings each, then "refused" | works: british `test_level_five_without_the_mark_of_kings`, `test_he_refuses` |
| The dead and the ashes never speak (a223cd0) | The same | works: british `test_the_dead_do_not_speak` |
| One fixed square to speak from, (32, 15) | Any side of him, wherever he is | works: british `test_he_stands_elsewhere` |
| Someone stands on that square, the only one that can be reached | 8 turns, then "in the way" | works: go `test_someone_stands_on_the_goal` |
| His gates throw the party about the castle (`nav.passable_fn`, af185fb) | Never walked over, unless one is the goal | works: route `test_a_castles_gate_is_no_way_through_but_can_be_the_goal` |

## Chests

| The old code deals with | The hands | Verdict |
|---|---|---|
| Near in a straight line but far to walk: 11,000 steps to and fro (0442fe7) | The walk counts, at most 3 steps | works: british `test_nor_one_close_by_with_a_long_way_to_it` |
| Between two chests (cab7a2a), or one it gets no closer to (`_chest_stalled`, d098998) | Only chests of the fight just over. If one can't be had, all are left | works: british `test_a_chest_the_fight_dropped_is_fetched`, `test_a_chest_that_cannot_be_had_is_left` |
| Left in an emergency (326f492) | Stopped, the hands forget the chest; a new order alone does not make them | works: british `test_a_new_order_leaves_the_chest_only_after_a_stop`. planner: it must stop them first |
| Who opens it, and not at all if a trap could kill (`_chest_opener`, `_chest_too_risky`) | The first living member, always | decided, 2 |
| Old chests far off, as a way to gold | Never | planner: "take a chest in view", a way to gold |

## Interruptions

| The old code deals with | The hands | Verdict |
|---|---|---|
| A fight gets the keys meant for a command; 24 of 92 games stood still | Each key answers the question on the screen | works: command `test_no_key_reaches_a_fight`, british `test_a_fight_in_the_middle_of_a_command` |
| A question nobody expected | Escape; after two in a row the job fails and names it | works: british `test_a_command_the_game_does_not_take` |
| The Book, the cards or the notebook is open | It waits | works: british `test_the_book_is_waited_for` |
| The player's Ztats window is left open | It is closed | not needed: only the player opens it, and the hands can't play under it |
| The game is won or everyone is dead | "Over", and the game's switches are put back | works: british `test_the_party_dies`, eyes `test_over_when_everyone_is_dead_or_exodus_has_fallen` |
| Two parts that undo each other's steps (`_pingpong_check`, 1d0d365) | One order, one route, and the headway rule | works: british `test_whatever_happens_it_ends` |
| Healing, curing, feeding and raising on the way | Never | planner: "About to die", "Poisoned", "Starving", "Someone has died"; casting comes with stage 3 |
| Readying gear, sharing food | Never | planner: ways done on the spot; the commands with stage 2 |
| Dungeons, Ambrosia, the Castle of Death | Not yet | later stage: 4 and 6 |
| Talking to the townspeople, pubs, oracles, exploring | Not yet | later stage: 7, discovery |
| The title screen, making a party, the speed keys | Not yet | later stage: 8, the change-over |

## Decided

As recommended, by the user, 2026-12-16.

1. **Squares under fire** wait for stage 3 and its real figures for hurts and
   deaths. Until then only the squares next to a monster count more. The lanes
   move with the ship every turn, and the old autoplay's worst loops came from
   going round them; all of 100 new parties reach Lord British without it. If it
   is wanted then, those squares join the ones that count as ten, when the route is
   chosen and at no other time.
2. **Who opens a dropped chest:** the living member best at avoiding traps, as in
   the old autoplay: a Thief first, then by dexterity. A trap can hurt or poison the
   opener, or poison everyone, and a bomb costs every member up to 85 HP. Built at
   the start of stage 3, as the eyes must then show that too; until then it is the
   first living member. A party that a bomb could kill is the planner's to judge, as
   an emergency. APPAR UNEM, which springs no trap, can come with the spells.
3. **Waiting on horseback** stays at 8 turns. People move only every other turn for
   a mounted party, so that is 4 of theirs: 3 of 100 mounted parties ended in "in
   the way". It is a safe failure, and the same order again is the cure.

## What the planner must take over

- Order again after "in the way" and "no headway"; in a crowd it usually works.
  "No way" is for good, until more is known.
- Watch for "Under fire", "Pinned" and "Shut in" while an order runs, and choose:
  move on, step out, engage, wait, bribe or fight. The hands walk on.
- Leave a town where the guards hunt.
- Stop the hands before giving an emergency's order, or they fetch the chest first.
- Heal, cure, feed and raise, and never set out with too little.
- Finish an errand that has set out, and don't change it at a gate.
- Wait for Dawn, by name, before ordering the hands in.
- Hunt, and fetch chests left lying, as ways of their own.
