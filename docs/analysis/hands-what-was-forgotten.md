# The hands: what the old autoplay knew

The new hands of Autoplay 2.0 (`py_exodus/hands/`) were built with the old
autoplay's files shut: stage 1, on foot up to Lord British (2026-12-16), and stage
2, a day in town (2026-12-17). After each stage those files were opened. This is what
they had learned the hard way, and what the hands do in the same spot, tried in the
game.

Verdicts: **works** (and the test that shows it), **planner** (the node or rule
of the 2.0 design it belongs to), **later stage** (of the hands), **not needed**,
**decided** and **stage 3** (decided too; both at the end). Nothing had to be fixed. Old functions are
in `controller.py` unless another file is named. Tests are in `tests/test_hands_*.py`:
go, british (`lord_british`), route, command, eyes, shops, bribe and day.

## Towns

| The old code deals with | The hands | Verdict |
|---|---|---|
| A crowd in the way: Grey's guild behind its pub, Fawn's grocer behind four thieves. It walked out and in again for ever (`_town_step_patient`, 013dd8a) | Go round, or wait 8 turns, then "in the way". 100 walks each, from inside the gate: to Grey's guild 91 at the first order, 9 at the second to fourth; to Fawn's grocer all at the first | works: go `test_through_a_crowd_that_moves` |
| The same order again after "in the way" in a crowd (it waited up to 40 turns) | The hands stop; someone must order again | planner: order again, up to three times, before the way counts as failed and rests |
| Leaving by the nearest edge, one step past row or column 63 (`_walk_out_of_town`) | The same | works: go `test_out_of_a_town`, route `test_where_the_game_lets_a_party_out_of_a_town` |
| In and out of a town because the errand changed at the gate (0442fe7, town 12) | One order at a time | planner: an errand that has set out is finished |
| Keeping to paths rather than grass (`nav.find_2d_step`, `prefer_paths`) | The shortest way | not needed: a step costs a turn on either |
| A town is as new at each visit | People's places are forgotten, opened doors are locked again | works: british `test_outside_the_castle_it_forgets_where_he_was`, route `test_lord_britishs_oracle_is_known_once_its_door_is_open_and_it_is_seen` |
| Dawn's gate is there only at two new moons (`_portal_dest`) | E twice, then "shut" | planner: waiting for Dawn is a way with a named end. Works as far as the hands go: british `test_the_gate_stays_shut` |

## Shops

| The old code deals with | The hands | Verdict |
|---|---|---|
| A list of shops typed by hand, with five missing (`services.py`, a43224c) | The order names the shop. Each of the 26 known to a walkthrough, 20 times from its town's gate: 516 done, 4 "in the way" in Grey | works: shops `test_every_shop_of_the_game` |
| Nobody behind the counter: keepers walk along it (`_shop_spot`, 89ed0cc) | Up to where one can be served from, and T again if he walks off | works: shops `test_a_keeper_who_wanders`, `test_the_keeper_walks_off_before_the_direction` |
| Moon's healer, level with a square that is taken (b503ca6; 8,000 steps in and out) | Another square of the counter; he comes along | works: shops `test_someone_stands_where_the_keeper_could_be_served_from` |
| Talking to a passing guard for ever (`_direction_to_npc`, c1ff750) | Only to a keeper, across his counter | works: shops `test_someone_else_in_the_street_is_no_keeper` |
| "Anything else?" answered yes: 44 keys for 2,200 gold (516e965) | As often as the order needs, then Escape | works: shops `test_from_sosaria_to_the_guild` |
| A member with 99 of a thing, asked again and again (`_answer_shop`) | Whoever holds fewest buys | works: shops `test_the_richest_has_no_room_for_more`, `test_nobody_has_room_for_more` |
| Someone in ashes sent to buy: 44,000 steps (b4d210c) | Only the living speak. The gold of the dead counts | works: shops `test_all_the_gold_with_a_dead_member`, `test_from_sosaria_to_all_alive` |
| Too little gold for everyone's food (296d7a5, a74a853) | As much as there is gold for, shared evenly | works: shops `test_thirty_seven_gold_buys_thirty_seven` |
| Joining more gold than a purse holds | What does not fit stays with the others | works: shops `test_gold_in_full_purses` |
| Handing gold on from a purse near 9,999, so that a chest's is not lost (`equipment.gold_hand_off`, 851281a) | They join gold, and never split it | later stage: 4, with the raids |
| How much food: 150, 300 or 400, by the gold in hand | What the order says | planner: the amount, and `stock` of the way "grocer" |
| 500 gold kept for a raising, before food and gear (81b419a) | They spend what the order takes | planner: a reserve must be added. `Errand.set_aside` keeps gold only for errands that wait |
| Gems, to look at each level of a raid (`_step_town`, `BUY_GEMS`) | Bought when ordered | works: shops `test_from_sosaria_to_the_guild`. When: planner, later, as no node in the tree asks for gems |
| Dawn's smiths, with +2 and +4 pieces | Not in the tables | not needed: Dawn is no place to go shopping (user, 2026-11-21) |

## The healer and the hungry

| The old code deals with | The hands | Verdict |
|---|---|---|
| Whether to pay: how big the wound, how near the healer, how much gold is left (`_paid_heal_patient`, 4598a81) | Everyone under the percentage in the order, the worst off first, while the gold lasts | works: shops `test_the_worst_off_is_healed_first`. When: planner, the cost of "pay_heal" |
| A recall from ashes is 900 gold, not 500 (bf21008) | The right service for each | works: shops `test_one_dead_and_one_in_ashes` |
| Resting and casting in town, begun at 70 percent of the hit points and ended at 85 (`_town_heal_due`, b92a470) | Never | planner: "rest" and "cast", and two numbers, never one. Casting comes with stage 3 |
| Not resting in Death Gulch, but for a few steps inside its gate (`_UNSAFE_REST_TOWN_MAPS`, `_dg_rest_spot`) | Never rest | planner: where to rest. The tree's "rest" names no place |
| A member raised without food died of hunger about 30 times, for 5,000 gold. So the dead are fed before the healer raises them (`equipment.food_hand_off`, bacb89c) | Sharing gives the dead nothing. Raised with no food, a member dies again if the pang of hunger falls between the raising and the sharing | stage 3, 1 |

## Gear

| The old code deals with | The hands | Verdict |
|---|---|---|
| A new party's daggers and cloth lie in the pack (`_maybe_ready_bare_kit`) | "ready" puts them on. So do "armed" and "armoured", before it buys anything | works: shops `test_everyone_uses_their_best`, `test_what_is_in_the_pack_is_readied_and_nothing_bought`. When: planner |
| Buying better: swords, chain, plate (`equipment.best_shop_upgrade`) | "armed" is a dagger for whoever has no weapon, "armoured" is cloth | stage 3, 2 |
| A spare goes to a comrade who can use it, and is sold only if nobody can (`equipment.hand_offer`, `excess_gear`) | A Wizard's sword was sold while the others held daggers | stage 3, 2 |
| A bow before a sword, as it shoots (`_weapon_score`); a plain bow kept beside the Exotic weapon (42a1142) | The highest letter, which strikes hardest. A Thief with a bow took the sword and sold the bow, and one with the Exotic sold the bow too | stage 3, 3 |
| Buying that bow, 350 gold, for whoever holds the Exotic and has none (`equipment.spare_bow_purchase`) | "armed" buys only daggers, for bare hands | stage 3, 3 |
| One piece handed to and fro, or handed on and dug up again (055eb57, 00e9067) | Gear is never handed on | not needed: Exotics go to whoever digs, so each can dig their own |
| The dead do not sell (b4d210c), and what is in use is not sold | The same | works: shops `test_what_the_smith_does_not_deal_in_is_kept`, `test_the_sword_is_readied_and_the_dagger_sold` |
| No trip only to sell, and no sale near death (`_sell_spare_gear`) | They sell when ordered | planner: the cost and the gates of "sell" |

## People and guards

| The old code deals with | The hands | Verdict |
|---|---|---|
| People who never move are walls to it, read from the map's data | They can't be told apart by looking. Each costs up to 8 turns, once a trip | works: go `test_the_long_way_round_is_taken_if_they_never_do` |
| Two people by turns in the way; routes that swap (8126b19) | It keeps its route, and waits rather than go where it saw someone stand | works: go `test_two_people_changing_places_do_not_make_it_dance` |
| Keeping out of reach of hostile people (`_town_danger_parts`, 48d3ed3), yet going past one when there is no other way (3a40b84) | A square beside someone hostile counts as ten; it is no wall | works: go `test_a_monster_by_its_looks_is_given_room`, route `test_wary_squares_are_walked_around_when_it_is_under_ten_steps_more` |
| Those who look peaceful and attack (Grey's thief, merchants in Devil Guard, Death Gulch and Dawn), read from the map's data | Taken for peaceful until they turn, as a player would | later stage: 7, when the notebook can tell the hands |
| Guards hunt after a town fight: drop everything, bribe, or walk out (`_flee_town`, `_hold_pocket`) | The order goes on. Eight guards killed the test party within 12 keys | planner: "Under fire" and "Shut in" |
| Bribing a guard who hunts, but never joining gold first, as he strikes in that turn (`_flee_town`) | With 100 gold in one purse he is gone before he strikes. With it split they join it first: 20 of 20 parties died | works: bribe `test_one_who_hunts_the_party`. Split gold: stage 3, 4 |
| Bribing the guard in the way, and only him (`_disc_bribe_follower`, 2c7813b) | The one from whose square the way on is shortest. Only when ordered | works: bribe `test_of_two_guards_the_one_in_the_doorway`, `test_not_one_who_is_in_nobodys_way` |
| A corner where Dawn's guards come one at a time, to be bribed (`_hold_pocket`, 88cea7e) | No | later stage: 7, Dawn's wizard |
| Prisoners let out follow the party and shut it in (`_disc_released`) | They open only the doors on their way | later stage: 7, talking behind doors |
| Shut in by one who follows and never steps aside (`_disc_released`, 9b79742; it starved over 22,000 turns) | 8 turns, then "in the way". Ordered to bribe, they get out | works: british `test_shut_in_by_a_guard_it_says_so`, bribe `test_bribed_he_leaves_and_the_party_gets_out`. When: planner, "Shut in" (wait, bribe, fight) |
| Never a fight in a town | The hands have no attack | planner: "engage" and "fight", with the user's rule on town fights |

## Doors

| The old code deals with | The hands | Verdict |
|---|---|---|
| Unlocking a door on the way, east or west only (`_step_or_unlock`) | U, with the key of any member, the dead too | works: go `test_through_two_locked_doors`, `test_the_dead_have_keys_too`, route `test_a_locked_door_is_stepped_onto_only_from_the_west_or_the_east` |
| A key and two bribes spent where a free way led round (2c7813b) | A free way first, however long, and no key because of a crowd | works: go `test_a_free_way_is_taken_though_it_is_longer`, `test_a_crowd_costs_no_key` |
| In and out of Death Gulch 745 times without a key to its grocer (`_can_shop_death_gulch`) | "No way", once they are in the town. The same with more doors than keys, and no key is spent | works: go `test_without_a_key_it_fails_at_once`, `test_no_key_is_spent_on_a_way_with_more_doors_than_keys`. Bringing the key: planner |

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
| Left in an emergency (326f492) | Left if the order is given with `leave_chests`, and fetched first if not | works: british `test_a_new_order_leaves_the_chest_only_when_told_to`. planner: it must say so with the order |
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
| Healing, curing, feeding and raising on the way | Never | planner: "About to die", "Poisoned", "Starving", "Someone has died". The healer, the grocer and sharing can be ordered now; casting comes with stage 3 |
| Readying gear, sharing food | When ordered, on the spot | works: shops `test_everyone_uses_their_best`, `test_sharing_takes_at_most_four`. When: planner |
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

## Decided for stage 3

By the user, 2026-12-17.

1. **Food for the dead.** The dead get an equal share of the food just before the healer
   raises them. Raised with 0 hit points and no food, every member died again in all of
   40 games: 3,000 gold for three dead, instead of 1,500. Fed first, all of 100 lived.
2. **Spare gear goes to whoever can use it better,** and only what nobody can use is sold.
   Where that happens was left to us: it is a standing need of the planner, "nobody
   carries a thing that is better than what a comrade has in use", met on the spot when
   there is no danger. So it follows a chest, a purchase or a fight alike, and selling
   waits for it. Whether the party should buy better is for the tree, once stage 3 shows
   how it fares.
3. **The bow is the best weapon,** as in the old autoplay: it strikes before the enemy is
   near. A sword hits for 3 more. The old autoplay also kept, or bought for 350 gold, a
   bow for whoever held the Exotic weapon.
4. **A guard hunts, and nobody has 100 gold alone** (as recommended; the user was told of
   it, not asked). The planner is told the fullest purse of a living member, and orders no
   bribe if it holds less than 100. Gold on the dead is no help: with 500 there and 20 on
   each of the others, the hands joined it first and all 10 parties died.

## What stage 3 must do in the planner

Tried with the planner as it is, beside the hands.

- **Name the shop** in each order (`Order.shop`), or it ends in "not built". It is the
  word the tree already has for the way's place: grocer, guild, weapons, armour, healer.
- **Gear is two visits,** weapons and armour. The tree sends the party only to the
  weapon smith, and asks for 320 gold though one cloth, 75 gold, is all it lacks.
- **Ready what is in the pack first.** The tree has no way for that, so a new party
  without gold would go hunting with its daggers in the pack.
- **Selling is two visits too, and one that sold nothing has failed.** The planner
  counts as spare what that smith does not buy: armour, or a +2 piece. The hands say
  "done". Near death and broke, the planner then ordered the same sale for ever.
- **A sale takes every spare the smith deals in.** The order can't name the pieces, so
  nothing is to be sold that the party wants to keep.
- **A full purse can end a sale too soon.** If the first seller's purse is full, the game
  cancels the sale, and the order ends in "refused" before the others have sold.
- **At the healer's: raise, share the food, cure, eat, then heal to 100 percent.** That is
  the order as things are today; from stage 3 on the sharing comes first. The
  raised have 0 hit points. On the 195 keys from Lord British's castle to Grey's guild,
  hunger took 37 hit points from each, and poison 87. The tree puts only the sharing before
  the healing. And a poisoned member may stay up to 10 points under what is ordered, so the
  need can still be unmet after "done": under an order for 70, one at 64 was left so.
- **An emergency must take the healer it is standing at.** Tried at Yew's healer with 6,000
  gold, no magic and someone at 20 percent. With a torch the planner walked off to a
  dungeon's fountain, at every level tried (1, 5, 12 and 20). Without one, and with two
  hurt and one poisoned, it went to Grey for torches first; at level 1 also with one hurt
  and one poisoned. It paid the healer from level 5 on with one hurt and one poisoned, and
  from 12 on with one hurt alone. The cause: the planner counts each price as steps to earn
  it, whatever gold is in hand. The 200 gold for each member hurt is 516 steps at level 1
  and 88 at level 5. The healer also costs a whole visit to a town, about 150 steps, though
  the party is at his counter. The way to the fountain is about 64 steps, and to the
  torches 210. That someone may die on the way is not counted.
- **Order again after "refused" at the healer's.** A member who needs the same service three
  times within one order, such as one poisoned again after each cure, ends it in a false
  "refused". The same order given again cures that.
- **Say who is raised first.** The hands take them in party order. The paper game takes
  healers first; the order has no field for it yet.
- **Order again after "in the way"** or "no headway", before the way counts as
  failed. Thieves plug the corridor to Grey's guild. Of 100 whole errands from Sosaria, 84
  were done at the first order, 14 at the second, the last two at the third and fourth. (The
  91 in the table above are for the walk inside the town alone.) As a failed way Grey rests,
  and the planner sends the party to the guilds over the sea, out of its reach.
- **Bring a key to a shop behind a door.** Too few keys is "no way". The tree's grocer asks
  for none, and Death Gulch's has a door.
- **Give a bribe a place:** where the party was going. The tree's way has none.
- **Watch for poison while an order runs.** A chest's gas trap can poison everyone after the
  curing. On seed 84 of the day one died of it, and a fight killed the rest.
- **Keep gold back.** The hands know of no reserve: the healer goes on while there is gold.
  The planner sets gold aside only for errands that wait. 500 for a raising must be added.

## What the planner must take over

- "No way" is for good, until more is known or the party has the keys.
- Watch for "Under fire", "Pinned" and "Shut in" while an order runs, and choose:
  move on, step out, engage, wait, bribe or fight. The hands walk on.
- Leave a town where the guards hunt.
- Give an emergency's order with `leave_chests`, or they fetch the chest first. Don't stop
  the hands for it: then they take the doors they opened for locked.
- Heal, cure, feed and raise, and never set out with too little.
- Finish an errand that has set out, and don't change it at a gate.
- Wait for Dawn, by name, before ordering the hands in.
- Hunt, and fetch chests left lying, as ways of their own.


---

# Stage 3: the opening

The new hands of Autoplay 2.0 (`py_exodus/hands/`) were built with the old
autoplay's files shut: stage 1, on foot up to Lord British (2026-12-16), stage 2,
a day in town (2026-12-17), and stage 3, the opening, up to level 5 (2026-12-17
and 18). After each stage those files were opened. This is what they had learned
the hard way, and what the new parts do in the same spot.

Stages 1 and 2 are above, as they were; this part brings their rows up to date. Stage 3's own findings follow, then what stage 4 needs, the questions
for the user, and an order of work.

**How stage 3 was read.** Only knowledge was taken out, never the old shape: what
situation the old code met, what it learned (from its comments, its git history
and `docs/analysis/open-questions.md`), and how that was measured. Every fact
below was checked against the game's own code (`screens/overworld.py`,
`world/chests.py`, `entities/party.py`, `combat/`). No number of the old code is
to be copied: where a number matters, the table says what it measures, and AP2
must measure it afresh.

Verdicts for stage 3: **need**, **way**, **gate**, **cost**, **emergency**,
**signal** (the words of the AP2 design) or **hands fact**, each marked
**exists** or **new**. **TANGLE** marks what the old code handled with a counter,
a timer, a tracker or a rule that undoes another rule: those are not translated,
they wait for the user (list near the end).

## What stage 3 settled

| Row (stage 1 or 2) | Now |
|---|---|
| Food for the dead (stage 3, 1) | Built: the raising itself shares the food, the dead included, at the last moment, and the hungry raise nobody (1f710a2, 95b6cb5) |
| Spare gear goes to whoever can use it better (stage 3, 2) | Built in the hands' gear (5a3b97d) and the tree's need `kitted` |
| The bow is the best weapon (stage 3, 3) | Built (5a3b97d). Buying a bow for the holder of the Exotic waits for stage 6 |
| A bribe from one purse (stage 3, 4) | Built: the tree's need `purse` |
| Who opens a dropped chest (decided, 2) | Rebuilt in stage 3 round 4: a chest in sight on Sosaria is the signal `chest`, an emergency below `shooter`. APPAR UNEM when a living member can cast it (a rest for its magic first); by hand, by the highest disarm_factor, only when nobody living ever can and nobody living could die of a bomb; otherwise left. The hands no longer fetch a fight's chests |
| Squares under fire (decided, 1) | Built: they count ten in a route, the hunt and Go never step into them and fail "under fire" if that is the only way, and a pirate hidden behind a forest is judged from the map (869cde7, db8949c, e60d7ae) |
| Whether to dodge, run or fight | `step_out` built; `move_on`, `engage` and the whole `pinned` emergency are still closed. That is the first finding below |
| Resting and casting, 70 and 85 percent | Casting built (cde4608). Two rests, outside and in a town, the planner chooses (6e5d7b5) |
| Where to patrol and hunt | The hunt walks a round of its ground near a town's gate (f7e8ee8). Its ground is on the coast: see "The hunt" below |
| Heal, cure, feed and raise on the way | Built as the emergencies `dying`, `poisoned`, `starving` (now above `dying`, 23ec97a) and `death` |
| Name the shop; gear is two visits; ready first; selling two visits | Built: the order names the shop; `buy_weapons`/`buy_armour`, `ready`, `sell_weapons`/`sell_armour` |
| Order again after "in the way" | Built in the player (`AGAIN`) |
| Keep gold back for a raising | Built: the grocer leaves the price of a raising (dcd0e30) |
| Buying better gear | Not built: the party fights with its daggers and cloth unless a chest gives better. See "Gear" below |

## Stage 3: the findings, most urgent first

### 1. Pinned by a pirate

AP2 today: every hunting spot rests after "under fire", then the last resort's
hunt fails at once, over and over, about 15,000 such errands in 14 of 100 games.

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **A pirate never leaves.** Monsters on Sosaria never vanish; every one walks toward the party each turn (on foot; mounted or at sea, every other turn). A pirate can't leave the water, so it stops at the water nearest the party and stays there as long as the party does. (`_update_creatures`, `_lw_monster_step`) | Waiting for a sea monster to move on starves the party beside it: 1,000 to 2,500 turns passed in four games (seeds 19, 35, 51, 75 at 263c610); 99219 stood out of reach by Lord British's castle for 1,900 turns and died of hunger with 959 gold. The user, playing that moment: "Standing in one place and starving guarantees it." | hands fact, new: "wait" is no way out from a pirate (it is for people in a town). The planner must never answer a pirate by waiting |
| **The only ways out are: away from the water, through the reach, or a fight.** A shot flies only 1 to 3 squares along a row, a column or a diagonal, so any square 4 or more from every water square is out of every pirate's reach | "Pirates are left to the escape: they can't leave the water, so walking inland does get out of range" (the old dragon code, 2026-11-23). Beside Moon a pirate shadowed a party that stepped up and down the shore until it wiped; two steps inland were out of range (seed 5, 2026-12-11) | Already true of `step_out` (exists). The pieces missing are the other two, below |
| **Through the reach.** A shot hits every living member for 8 to 85 HP (the C64 bomb, mean about 46), half the time a shooter fires, on its own turn | User, 2026-12-14: "can we withstand it? great, then let's take the hit and move on". The old code let a party cross when every living member could take two worst shots; "healthy" (40 percent) was not enough: two parties at 74 and 33 HP stayed in a lane and lost three members to two hits (seeds 50 and 92). Four games that bounced in and out of a lane (batch 053686b) were won by walking on | way `walk_through` of `pinned`, exists in the tree, closed. Its **pack** is the HP to take the shots of the walk: a fact of the world (how many turns in reach, half of them a hit, up to 85 each). A new party has 150 HP each, under two worst shots, so it would cross only short reaches. The number of shots to allow must be measured afresh |
| **A fight.** A pirate beside the party (one square, not diagonal) starts the fight itself. A pirate fight is a fight with 1 to 8 thieves, like any other, and leaves its frigate | Under fire on foot, the old code attacked a pirate next to it, and stepped beside one to fight it, whenever nobody was under 40 percent, at any level (user ruling 2026-12-13: "run or engage; never stand in the line of fire"; discovery seeds 2 to 7 all won after it). It went looking for pirates only at level 8 and up, healthy and not poisoned (beb0b18). In AP2's own games thieves and their kin (brigand, cutpurse) are the deadliest fight of levels 1 and 2: 74 of 414 deaths | way `engage` of `pinned`, exists, closed. Its gate: HP, as the tree has (70 percent); whether a level 1 or 2 party should engage at all must be measured (how often the thieves kill someone, against walking through) |
| **What sets "pinned" off.** The hands already say it: Go and the hunt fail "under fire" when every way goes through a reach, with no key pressed | The old code had no single signal: a dozen counters each caught one shape of it (see TANGLE 1 to 4) | signal `pinned`, exists in the tree, never set. The hands' "under fire" failure is the signal, not a failed way. Today the planner rests the way and the spot instead, which is why the last resort fails in the same game turn, over and over. With the emergency served, nothing rests and nothing is counted |
| **Where the shooter will be.** A pirate moves first and fires after: toward the party, the diagonal step, else the vertical, else the horizontal, onto water only | Judged by where the pirate stood, a party walked the shore one row ahead of it, under fire every turn (seed 5, 900b890). Judged by its next square, it went inland | hands fact, new: `fire.in_reach` judges from the shooter's next square. In AP2, 16 of the 40 shots of Task 7 came while stepping out |

### 2. The hunt, and Britain's gate

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **The opening's home is a pirate's coast.** Lord British's castle (45,18) and Britain's gate (46,19) touch the sea; the new party starts at (44,20), two squares from it. Land a few steps west is far from water: (46,23) is 4 squares from any water, (37,19) 8, (33,20) 12 | The old hunt for parties under level 3 walked a small loop inland of Britain, west and south of the gate, then the whole continent when nothing came | hands fact or spot data, new: **a hunt's ground lies off the coast**, every square of its round 4 or more from water, near the town it serves. Today `hunt` centres on the gate itself, so its east leg is in the sea and every pirate can reach it. A centre about 12 from water keeps the whole round (8 steps) out of reach; at Britain that is about 14 steps from the gate. This one fact removes most of "pinned" for the hunt. AP2 must measure fights per hunt there |
| **Monsters come from everywhere.** 32 slots on Sosaria; about one new monster in 22 turns while a slot is free, on a random square of grass (land kinds) or water (sea kinds), never in the party's row or column; all walk toward the party | A spot nothing reaches has its slots full of monsters caught on the land; none come, none spawn. The old code went wider after a quiet spell (batch 67c0de5 seed 61: 3,400 turns on two squares). Circling Britain alone starved parties that met nothing (batch 775884a seeds 35, 50, 60: 1,900 steps, no fight) | exists: the hunt fails "nothing came" and the planner picks another ground. The old quiet counter is TANGLE 7, already replaced |
| **A hurt party at the gate.** The map stands still while the party is in a town: whatever was off the gate when it went in is there, at the same square, when it comes out | A living member under 30 HP walked out of a town 302 times in 92 games; 52 times that member was dead within 300 steps (six sets, 2026-12-15). 43290: a Cleric raised at Moon walked out at 2 HP and the first shot killed it again | hands fact, new: the last look at Sosaria stays true while the party is inside, so the hands can tell, in town, that the gate is in reach. Then the same signal `pinned`: its `walk_through` packs the HP for the shots, met inside by casting, resting in town or the healer. No new rule. Of AP2's 38 shot deaths at deb3e80, most at Britain's gate with pirates in sight: not traced yet, a trace comes first |
| **The last steps in.** A town is out of all fire, and the gate square itself is in reach at Britain and Moon | Within a few steps of a gate, the old code walked in through the lanes (seed 3 of 2026-12-08 died stepping on and off Moon's gate; seed 128 starved beside one with 884 gold) | covered by `walk_through` above: the reach before a gate is short, so few shots |

### 3. Chests

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **What a chest holds.** 12 to 27 or 48 to 63 gold, and one time in four a weapon (dagger to two-handed sword) or armour (cloth to chain). A chest left on Sosaria stays | A chest is worth two steps, "unless spending them courts catastrophe" (user 2026-11-23) | exists (the hands fetch the last fight's chests) |
| **Its trap.** Half the chests are trapped: acid 9 in 16 (the opener, 0 to 37 HP), poison 3 in 16 (the opener), bomb 3 in 16 (every living member 8 to 85, and no gold), gas 1 in 16 (everyone poisoned). The opener dodges with a byte roll under DEX, plus 129 for a Thief and 65 for a Barbarian, Illusionist, Ranger or Alchemist: a DEX-25 Thief 6 in 10, a DEX-25 Fighter 1 in 10 | A Thief opened chests at 28 to 49 HP on the way to a raising and the traps killed two (batch 1dabee2, seed 27). A DEX-25 opener set off a trap with the Cleric dead; the poisoned party met dragons on the way to a cure and wiped (trace 2026-11-22). So the old code left the chest while any living member could not take one bomb | **Poison at levels 1 and 2 comes only from chests.** The game poisons in a fight only for a Man-O-War, a pincher or a balron, and none of them comes before level 3. AP2's games at deb3e80: poison 86 deaths, bombs 34. The user's rule (opener not near death, 25 percent) still lets a bomb kill a member at 37 to 85 HP. **Decision for the user:** the old bar (no member could die of a bomb) as the hands' fact, in place of near death |
| **APPAR UNEM** (the Cleric's B, 5 MP) opens the chest with no trap at all. It fails one time in four; the MP is spent and the chest stays, so a second cast does it | The old code cast it whenever someone had 5 MP, and opened by hand only with no caster in the party. A party with a Cleric short of MP did not open by hand: the chest waited (chests keep). Level 8 and up, by hand only if no caster | hands fact, new: the opener is the spell when a living caster has 5 MP, else the best trap-avoider (the user's rule). Waiting for 5 MP is a pass with a named end. The cost: about 7 MP a chest, a third of a small heal. Against it, AP2's 120 deaths from poison and bombs. **For the user**, as it changes their rule of 2026-12-18 |

### 4. Healing, casting and resting

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **What healing costs, from the game's rules.** On Sosaria each turn: magic +1 (a Druid +2), a tenth of a ration eaten, HP +1 every 10th turn, poison -1 HP. In a town, castle or dungeon all of it every 4th turn. So: a small heal (10 MP, 11 to 30 HP) costs about 4 rations of the party's time, about 0.2 gold a hit point; a rest costs 1 ration a hit point, outside (10 turns a point, where monsters come) or in a town (40 turns a point, safe); a healer 200 gold to full health | The old code cast a small heal at every step on which someone was under 85 percent and a caster had 10 MP, whatever the errand, walking or hunting (user idea 2026-12-05: "walk while healing"). It paid a healer only for a wound of 200 HP or more (a level 1 member has 150), or when the weakest was under half (2026-12-15: nearly every party wiped on patrol had its weakest under half) | **The Cleric's magic is the opening's healer.** A fight costs the party about 47 HP (AP2, Task 3): two small heals. The hunt that fought it takes about 70 turns, in which the Cleric's magic comes back 70 points. AP2 casts only in the `dying` emergency or when a way packs HP, so the magic sits full while the party hunts hurt. **The hunt packs HP**, met by `cast_heal` when magic is in hand: a pack entry on `hunt`, new; the way exists. If a pack can be met only by a rest, the hunt would wait for it: the bar must be measured so that it does not (round 5). **Built (round 5):** the hunt packs HP to the tree's `fit` line (70, also the dying fill and the raids' pack); a cast order is done once the magic in hand is spent, so the planner rests for the next heal's magic (about 13 turns) rather than for health. 100 real games: 95/5/0 to 100/0/0, deaths 23 to 1, the living's health as a fight begins 79 to 89 (median), casts out of a fight 287 to 3,017. The pack met by resting for health: 24 times in 15 games, about 650 turns each, ended by the errand's budget |
| **Two lines, never one.** Lord British adds 100 to the maximum HP at each level and heals nothing, so a level drops every member's percentage | Rest in a town begun at 70 percent and ended at 85 was kept for the visit; with one line, a level-up alone kept the party passing beside him for up to 550 turns (trace 2026-11-25) | exists: the emergencies have an "off" line and a "fill" line. Only the way the old code held them (a latch for the visit) is TANGLE 8, and it is not needed |
| **No rest with danger near.** | Never pass with a monster within 7, after a hit on this square, at 0 food, or on an errand for food, a cure or a raising | exists in part: the hands' `rest` fails "hungry" and "poisoned". The rest is answered by the user's decision of 2026-12-18 (rest outside or in town, by cost) and by the hunt ground off the coast. Measure how often a rest outside is broken by a fight |
| **Curing.** ALCORT (35 MP) cures one member. Poison takes 1 HP a turn, and magic comes back 1 a turn: in a town both every 4th turn | The old code waited for the cure's magic when every poisoned member would still have 25 HP more than the turns the wait takes (user 2026-11-22: a Cleric with WIS 35 walked the party to a healer). It held the cure's 35 MP back from small heals while all were over 25 HP | way, new: **waiting for the cure's magic while poisoned**. The tree's `cast_cure` packs `cure_mp`, met only by the two rests, which refuse a poisoned party. A wait whose gate is a fact of the world (the poisoned outlast it) and whose end is named (35 MP). Holding magic back is the tree's order (cure above heal), not a new rule |
| **Raising.** The Cleric's N (65 MP) raises; it fails one time in four and leaves ashes, and a recall from ashes is 900 gold, not 500 | Cast whenever a caster had 65 MP. "Death of one member often spirals, especially because it's often the healer who dies first" (user): 102 of 134 wiped parties had someone dead 300 steps or more, and 80 never held 500 gold again | exists (`cast_raise`, `pay_raise`). A level 1 to 4 Cleric seldom has 65 MP. The cost of the spell should carry its quarter of ashes: a cost, exists, its figure to be set |

### 5. Gear

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **A weapon matters much more than armour at the start.** A blow does about rand(STR) + STR/2 + 4, plus 3 for each step of the weapon (dagger 1, mace 2, sling 3, axe 4, bow 5, sword 6, two-handed 7). Armour only lowers the chance of being hit: 8 in 16 bare, 8 in 17 cloth, 8 in 18 leather, 8 in 19 chain, 8 in 20 plate | The old code bought the best piece the gold allowed, before hunting: first a piece for anyone with none, cheap and at the nearest town (pieces up to 150 gold), then the best upgrade for anyone, its gold pooled. From level 3 it kept 500 gold back for a raising. Chain and plate were weighed up, or fighters never left leather. 2026-12-14 (user): gear before pub lines; a new party spent nearly all its gold on gear | need, new: **outfitted**, an earned need tested by the View ("no living member could have a better piece that the gold beyond the reserve buys"), with the existing ways `buy_weapons` and `buy_armour` buying that piece. It sits before `experience` in the quest. The reserve is the tree's (the price of a raising). No figure of its effect was ever measured: AP2 must measure deaths and HP lost per fight with and without it |
| **Which class takes what** (Book of Lore): a Wizard only a dagger and cloth, a Cleric a mace and chain at most, a Thief up to a sword and leather | Pieces bought only for who can ready them; a dagger for a Wizard only when asked | exists (`entities/gear.py`, the hands' gear) |
| **The cheap missile.** A sling (60 gold) shoots, as a bow does, for a Thief or a Fighter | Ranked above both swords, as it strikes from afar | the order of weapons is the user's (bow first): whether the sling goes before the swords is **for the user**, as it extends their ruling |

### 6. Food, and the poor and hurt

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **The hunt barely feeds itself.** A ration is 1 gold and a party of four eats 4 every 10 turns on Sosaria. AP2's hunts at levels 1 to 4: about 38 gold and 26 rations a fight. Standing by the castle with no care, 20 parties earned 595 gold in 1,500 turns and ate 600 | The old code bought food under 75 each, and while someone lay dead it let food run down to 40 each, so that a party just able to pay the healer was not put back under the price (batch 775884a seed 3 spent 80 of 490 gold on food with the Cleric dead, and wiped) | exists: the grocer's reserve (the price of a raising). The new lesson is the one above: a young party has no gold to spare for healers, so the cheap ways (casting, the chest spell, no poison) are what keeps it alive |
| **Starving is slow; poison is fast.** At 0 food a member loses 5 HP every 10 turns; poisoned, 1 HP every turn | A broke party (under 30 gold) with someone at 0 food hunted even when hurt, if everyone had 30 percent and no sea monster was near | exists: `hunt_hurt` with the gate `stranded` |
| **Food against the outing's length.** | The old code counted food for each long trip by its measured length (Ambrosia, the last castle) and a margin, from traces | gate, new: each way that sets out packs the food for its length (its cost in turns, a tenth of a ration a turn on Sosaria), above the starving line. The tree today packs food only for raids and trips by sea. The test that shows the lack is AP2's xfail `test_lord_british_has_no_counter` (a party at 24 rations each goes for a level). Task 7 noted it needs an "afford it" exception: **for the user**, with round 8 |
| **Recovering when poor and hurt.** | The old answers: heal with spells as magic comes, rest only in a town, the healer only for big wounds, stay near a healer and hunt for a raising's gold | Mostly the pieces above: casting during the hunt (4), no hand-opened poison (3), the hunt off the coast (2). After those, measure the `dying` emergency again before building anything for it |

### 7. The risk of death

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **The game picks the monsters by level.** A new monster may be of a kind worth at most 4 + 2 x the living members' average level in experience: level 1 meets orcs, skeletons, thieves, giants and pirates; 2 adds fighters and daemons; 3 wizards and pinchers (which poison); 6 serpents and dragons; 8 the Man-O-War and balrons | Below level 8 the old hunt left dragons alone (batch 1c7525f: about 15 of 49 wipes were parties of level 1 to 5 walking up to dragons). Otherwise it chased every land monster in sight. Pirates were sought only from level 8 | hands fact, exists: the hunt chases what it sees and lets pirates be. Dragons come only from level 6, so for the opening nothing more is needed. From stage 4 on the hunt's "let be" list must follow the level |
| **Pricing the risk.** AP2 measured deaths per thousand errands at levels 1 to 4 (Task 7): hunt 27, a town visit 47, a sale 286 | The old code had no price; it had HP bars on each act (no chase under 85 percent, no fight under 40, no chest without a bomb's worth, two shots to cross a lane) | cost, new: a way's cost adds its measured deaths times the price of a raising, in steps. One formula in the costs, no rule. It waits for the measured table (user, 2026-12-18) |

### 8. Fleeing

| The game, and the situation | The old autoplay's lesson | Into AP2 |
|---|---|---|
| **There is no fleeing a fight**: stepping off the arena is blocked. A monster beside the party (one square) starts the fight, and on foot monsters move as fast as the party | "On foot a step away from an adjacent monster only delays the fight" (user rule 2026-11-21: outrun it to a town, or fight it; no zig-zagging) | hands fact, exists: the hands walk on and fight when caught |
| **A town as refuge.** Monsters wait outside: the map stands still while the party is in | Only when badly hurt (under half in all, or anyone under 30 percent), only if the gate is nearer the party than to every chaser, and only if the party can heal inside; else running in and straight back out "is the worst of both" (user report 2026-11-21) | way, new, low in the order: "duck into a town" for `dying`, its gate the race to the gate (a fact) and a way to heal inside. Not needed before the measures of rounds 1 to 5 show deaths on the way to healing |

## What stage 4 (dungeons) needs

From the old dungeon code (`dungeon_raid.py`, `dungeon_knowledge.py`, the controller's dungeon steps), knowledge only:

- **Time is 4 times slower inside:** magic, healing, poison and food all tick every 4th turn. A dungeon's step counts, its turn hardly.
- **Chests deeper are worse:** a bomb adds 8, 10, 18 ... 40 HP by the level (BCD), so up to 117 on the eighth. APPAR UNEM matters more, and the "can take a bomb" bar rises with depth.
- **A Thief at high DEX dodges most traps** (DEX 99: 28 in 256 go off). The old code let the Thief open raid chests by hand once DEX was high or a cure was at hand (an experiment, user 2026-12-02); otherwise APPAR UNEM. For the user then.
- **Fountains look alike until someone drinks:** heal, cure, poison, acid. Drink only known heal and cure fountains; in discovery the fittest member over 60 percent tastes an unknown one. Never drink a poison or acid one again.
- **Traps can't be seen** (user 2026-12-15); discovery learns each by springing it. Pits are seen only straight ahead.
- **HP bars by depth, two of them:** one to go down to a level, a lower one to stay there, so it never see-saws on a ladder. Measured afresh by depth.
- **Rods burn** (the old code: 50 HP); touch only with HP to spare after the burn, healing first with spells if needed.
- **A cure in a dungeon only when the poison is dire:** a party that walked back to a cure fountain each time was poisoned again (Fires of Hell, user 2026-11-25). The old code latched this for the visit: TANGLE 9.
- **Leave at once** on a death, at 0 food, or in the dark with nothing to light; torches packed for the levels (the old code: 4 for the top three, 10 for Kings, 30 for the deep Marks), each to be measured.
- **Strange winds and gremlins** are kept off once met (winds blow out light, gremlins eat food).
- **Only the stone view's six squares ahead are known**; a secret door looks like a wall; when no way down is in sight, a gem shows the level.
- **The door of a dungeon:** a search out of torches and magic went in and out for good; a search buys its torches first. AP2's rule for a failed way (it rests) covers the rest.

## TANGLE: for the user

Each is a mechanism of the old code for one of the situations above. None is
translated. For each, the AP2 piece above is offered as the alternative; the user
decides whether any is still wanted.

1. **The gate wait** (`_GATE_LANE_WAIT`): a hurt party refused a step into a lane near a gate ten times, then walked in. A counter. AP2's alternative: `pinned`'s `walk_through`, with its HP pack.
2. **Pinned passes** (`_PINNED_PASSES`): a patrol with every way shut passed 20 turns, then walked on ignoring the walls. A counter. Alternative: the same signal and ways.
3. **The ping-pong check** (`_pingpong_check`, `_PINGPONG_COMMIT`): 24 moves on 4 squares with HP lost broke the loop, and a healthy party stopped dodging for 12 turns. A loop-breaker. Alternative: none needed; one order and one route.
4. **Two turns on one lane square** (2026-12-13, `no_yield`) and **the lane push** (`_BOUNCE_TURNS`, `_LANE_PUSH_TURNS`): stopped the trip and the escape undoing each other. Trackers. Alternative: none needed.
5. **The hunt's fixed target beside a pirate** (`_hunt_target_for`): kept one square so the party did not re-aim each turn. A tracker. Not needed while the party does not hunt pirates.
6. **The capture stall** (`_CAPTURE_STALL_TURNS`, `_CAPTURE_SHUN_TURNS`) and **the dragon's refuge cooldown** (`_REFUGE_COOLDOWN`, `_ESCAPE_CAP_TURNS`): counters and cooldowns, for stages 5 and later.
7. **The quiet patrol** (`_GRIND_QUIET_LIMIT`, `_GRIND_DEAD_LIMIT`): counts of turns without a monster before going wider. AP2 already has its own end ("nothing came", then another ground); listed so the user knows it was seen.
8. **The town-rest latch** (`_town_heal_visit`): kept resting until 85 percent for the rest of the visit. A latch; AP2's two lines on an emergency do the job.
9. **The dungeon cure latch** (`_cure_latch`): once poison was dire, cure mode held until cured or out. A latch, for stage 4.
10. **Paid heals switched off, then on after 300 turns** (`_paid_heal_off`, `_PAID_HEAL_RETRY_MOVES`): a counter. AP2's rest for a failed way replaces it.

Three questions are decisions rather than tangles, marked "for the user" above: the chest bar (a bomb, or near death) and APPAR UNEM first; the sling before the swords; and food packed by an outing's length for a party that cannot afford it.

## Proposed order: small rounds

Each round is one piece, then 100 games (seeds 0 to 99) from a snapshot, against
the round before. Every round also keeps "no game ends in neither". Rules are judged on real games; paper games only tune numbers (user, 2026-12-18).

| Round | The piece | Success is |
|---|---|---|
| 1 | **The hunt's ground off the coast** (hands fact or spot data): every square of the round 4 or more from water, near the town | "Under fire" failures of the hunt near 0 (today about 14,700); pinned chains gone; fights per hunt and turns per fight no worse (0.89 and 75) |
| 2 | **"Under fire" from the hands sets off `pinned`**, and `walk_through` opens with an HP pack for the shots of its walk; the last look at Sosaria counts inside a town | No two errands in the same game turn after an "under fire"; shot deaths (38) down, Britain's gate first; no game stalls |
| 3 | **Reach judged from the shooter's next square** (`fire.py`) | Shots taken while stepping out (16 of 40 in Task 7) down |
| 4 | **APPAR UNEM first, and the chest bar** (after the user's answer) | Poison deaths (86) and bomb deaths (34) down; chest gold about the same |
| 5 | **The hunt packs HP, met by casting** | Members under a quarter at a hunt's start down; `dying` emergencies down; rests and food spent on them down |
| 6 | **Waiting for the cure's magic while poisoned** | `pay_cure` trips and poison deaths down |
| 7 | **Outfitted**: better gear as the gold beyond the reserve allows | Deaths per fight and HP per fight down; gold at level 5 no worse than the cost of the gear |
| 8 | **Food for the outing's length** (after the user's answer) | Hunger deaths (41) down; the xfail test passes |
| 9 | **Risk in the cost**: measured deaths times a raising's price, once the measured table is applied | Sales and town visits chosen less when deadly; reached level 5 up |
| 10 | **`engage` a pirate**, only if rounds 1 and 2 leave pinned games | The games still pinned come free; thief deaths not up |
| 11 | **Duck into a town**, only if deaths on the way to healing remain | Those deaths down |

Rounds 1 to 3 answer the user's first two items and are each a few lines. Round 4
waits for the user's answer on the chest bar. If any round needs a second round on
the same problem, it stops for the user (constraints).

## Decided by the user, 2026-12-18 (after this reading)

- **Chests are opened on the spot.** APPAR UNEM when a living caster can cast it; if one could but lacks the MP, pass for it when there is no danger, then cast. If nobody can ever cast it, the best trap-avoider (a Thief first, then by dexterity) gets it. A chest waits only when staying to open it is dangerous. Not the old habit of leaving chests to collect later.
- **The sling ranks above the swords**, as the bow does: it strikes before the enemy is beside the party.
- **Pirates and sea monsters are fought when the party is strong enough.** They build up along the coast, their ships are needed later, and a beaten pirate shoots no more. Don't stand in cannon fire, and don't walk through it when it would kill; never avoid pirates as a rule.
- **The patrol keeps off the coast, near towns,** covering decent ground: a round between towns rather than a small circle, found by measure.
- **Outfitting moves up**, right after the patrol.
- **Food for an outing's length** is wanted, but after the pieces above.
- **The ten TANGLE items:** none come over.

The order of work that follows: 1 the patrol ground off the coast, between towns; 2 outfitting, with the sling's rank; 3 pirates, engaged when strong enough and walked through when pinned; 4 a pirate's reach judged from its next square; 5 chests; 6 healing by spell on the hunt; 7 waiting for the cure's magic; 8 food for the trip; 9 the risk of death in the costs; 10 ducking into a town.
