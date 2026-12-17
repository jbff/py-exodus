# The hands: what the old autoplay knew

The new hands of Autoplay 2.0 (`py_exodus/hands/`) were built with the old
autoplay's files shut: stage 1, on foot up to Lord British (2026-12-16), and stage
2, a day in town (2026-12-17). After each stage those files were opened. This is what
they had learned the hard way, and what the hands do in the same spot, tried in the
game.

Verdicts: **works** (and the test that shows it), **planner** (the node or rule
of the 2.0 design it belongs to), **later stage** (of the hands), **not needed**,
**decided** and **open** (both at the end). Nothing had to be fixed. Old functions are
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
| A member raised without food died of hunger about 30 times, for 5,000 gold. So the dead are fed before the healer raises them (`equipment.food_hand_off`, bacb89c) | Sharing gives the dead nothing. Raised with no food, a member dies again if the pang of hunger falls between the raising and the sharing | open, 1 |

## Gear

| The old code deals with | The hands | Verdict |
|---|---|---|
| A new party's daggers and cloth lie in the pack (`_maybe_ready_bare_kit`) | "ready" puts them on. So does "geared", before it buys anything | works: shops `test_everyone_uses_their_best`, `test_what_is_in_the_pack_is_readied_and_nothing_bought`. When: planner |
| Buying better: swords, chain, plate (`equipment.best_shop_upgrade`) | "geared" is a dagger and cloth for whoever has nothing | open, 2 |
| A spare goes to a comrade who can use it, and is sold only if nobody can (`equipment.hand_offer`, `excess_gear`) | A Wizard's sword was sold while the others held daggers | open, 2 |
| A bow before a sword, as it shoots (`_weapon_score`); a plain bow kept beside the Exotic weapon (42a1142) | The highest letter, which strikes hardest. A Thief with a bow took the sword and sold the bow, and one with the Exotic sold the bow too | open, 3 |
| Buying that bow, 350 gold, for whoever holds the Exotic and has none (`equipment.spare_bow_purchase`) | "geared" buys only daggers, for bare hands | open, 3 |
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
| Bribing a guard who hunts, but never joining gold first, as he strikes in that turn (`_flee_town`) | With 100 gold in one purse he is gone before he strikes. With it split they join it first: 20 of 20 parties died | works: bribe `test_one_who_hunts_the_party`. Split gold: open, 4 |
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

## Open, for the user

1. **Food for the dead.** The healer raises a member with 0 hit points, and with no
   food the next pang of hunger can kill again, for another 500 gold. With no food in
   the whole party, every member raised died again in all of 40 games: 3,000 gold for
   three dead, instead of 1,500. Recommended: one more kind of sharing, which gives the
   dead an equal share too, ordered at the healer's just before the raising. Tried with
   H by hand: all of 100 lived.
2. **Better gear.** Nobody hands a spare piece to a comrade, and nothing asks for more
   than a dagger and cloth. Recommended: "ready" also hands a spare to whoever would
   use it (H does that), and selling waits until that is done. Whether the party should
   buy better is for the tree, once stage 3 shows how it fares.
3. **Bow or sword.** Each letter adds 3 to the damage, so a sword hits for 3 more than a
   bow, but the bow shoots. The old autoplay took the bow until the end of the quest.
   It also bought a spare bow, 350 gold, for whoever held the Exotic weapon.
   Recommended: the same, unless the first real fights of stage 3 say otherwise.
4. **A guard hunts, and nobody has 100 gold alone.** Recommended: the planner is told
   the fullest purse of a living member, and orders no bribe if it holds less than 100.
   Gold on the dead is no help: with 500 there and 20 on each of the others, the hands
   joined it first and all 10 parties died.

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
  the order as things are today; if open 1 is accepted, the sharing comes first. The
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
