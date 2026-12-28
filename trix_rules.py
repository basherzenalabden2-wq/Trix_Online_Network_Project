#!/usr/bin/env python3
"""
قواعد ومحرك لعبة التركس (Trix Game Rules & Engine)
يحتوي هذا الملف على جميع ثوابت وقواعد لعبة التركس، توزيع الأوراق،
التحقق من الحركات القانونية، حساب النقاط، ومنطق البوتات.
"""

import random
import threading
import uuid
from datetime import datetime

# ===================== ثوابت لعبة التركس =====================
SUITS = ["S", "H", "D", "C"]  # Spades ♠, Hearts ♥, Diamonds ♦, Clubs ♣
RANKS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
RANK_VAL = {r: idx + 2 for idx, r in enumerate(RANKS)}

CONTRACTS = {
    "king_of_hearts": {
        "id": "king_of_hearts",
        "name_ar": "شيخ الكبة",
        "desc_ar": "تجنّب أخذ شيخ الكبة (K♥) = -75 نقطة",
        "type": "trick",
    },
    "queens": {
        "id": "queens",
        "name_ar": "البنات",
        "desc_ar": "كل بنت (Q) = -25 نقطة (المجموع -100)",
        "type": "trick",
    },
    "diamonds": {
        "id": "diamonds",
        "name_ar": "الديناري",
        "desc_ar": "كل ورقة ديناري (♦) = -10 نقاط (المجموع -130)",
        "type": "trick",
    },
    "ltoosh": {
        "id": "ltoosh",
        "name_ar": "اللطوش",
        "desc_ar": "كل لطشة (جولة) تأخذها = -15 نقطة (المجموع -195)",
        "type": "trick",
    },
    "trix": {
        "id": "trix",
        "name_ar": "تركس",
        "desc_ar": "رتّب الأوراق بدءاً من الولد (J): الأول +200، الثاني +150، الثالث +100، الرابع +50",
        "type": "trix",
    },
}

TRIX_SCORES = [200, 150, 100, 50]


# ===================== أدوات أوراق اللعب =====================
def card_suit(card):
    return card[-1]


def card_rank(card):
    return card[:-1]


def card_sort_key(card):
    suit_order = {"S": 0, "H": 1, "C": 2, "D": 3}
    return (suit_order.get(card_suit(card), 9), RANK_VAL.get(card_rank(card), 0))


def create_deck():
    return [f"{r}{s}" for s in SUITS for r in RANKS]


# ===================== محرك لعبة التركس (Server-Authoritative) =====================
class TrixGame:
    """يدير حالة لعبة التركس وقواعدها الخمسة بشكل آمن للتزامن."""

    def __init__(self, bot_delay=0.65, trick_pause_delay=1.8, on_save_result=None):
        self.lock = threading.Lock()
        self.bot_delay = bot_delay
        self.trick_pause_delay = trick_pause_delay
        self.on_save_result = on_save_result
        self.reset_game()

    def reset_game(self):
        if getattr(self, "_bot_timer", None) and self._bot_timer.is_alive():
            self._bot_timer.cancel()
        if getattr(self, "_trick_clear_timer", None) and self._trick_clear_timer.is_alive():
            self._trick_clear_timer.cancel()

        self.game_id = str(uuid.uuid4())[:8]
        self.phase = "lobby"  # lobby | choose_contract | playing | contract_summary | game_over
        self.mode = "single_kingdom"  # single_kingdom (5 contracts) | full_game (20 contracts)
        self.players = []
        self.kingdom_owner_idx = 0
        self.kingdoms_completed = 0
        self.total_kingdoms = 1
        self.available_contracts = list(CONTRACTS.keys())
        self.current_contract = None
        self.turn_idx = 0
        self.current_trick = []
        self.last_trick = None
        self.tricks_played = 0
        self.trick_clearing = False
        self.trix_layout = {s: [] for s in SUITS}
        self.trix_finish_order = []
        self.action_log = ["تم إنشاء غرفة لعبة التركس. بانتظار انضمام 4 لاعبين..."]
        self.result_saved = False
        self.contract_history = []
        self._bot_timer = None
        self._trick_clear_timer = None

    def _log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.action_log.insert(0, f"[{ts}] {msg}")
        self.action_log = self.action_log[:20]

    def join_player(self, name):
        clean_name = (name or "").strip()[:24]
        if not clean_name:
            return None, "يرجى إدخال اسم اللاعب."

        with self.lock:
            # السماح بإعادة الاتصال بنفس الاسم إذا كان اللاعب موجوداً مسبقاً
            for p in self.players:
                if p["name"].lower() == clean_name.lower() and not p["is_bot"]:
                    return p, None

            if self.phase != "lobby":
                return None, "اللعبة قد بدأت بالفعل. يمكنك متابعتها أو إعادة ضبط الغرفة."
            if len(self.players) >= 4:
                return None, "الغرفة ممتلئة (4 لاعبين كحد أقصى)."

            player = {
                "id": str(uuid.uuid4())[:10],
                "name": clean_name,
                "is_bot": False,
                "hand": [],
                "score": 0,
                "round_score": 0,
                "tricks_won": 0,
            }
            self.players.append(player)
            self._log(f"انضم اللاعب {clean_name} إلى الطاولة ({len(self.players)}/4).")
            return player, None

    def add_bot(self):
        with self.lock:
            if self.phase != "lobby":
                return None, "لا يمكن إضافة بوت بعد بدء اللعبة."
            if len(self.players) >= 4:
                return None, "الغرفة ممتلئة (4 لاعبين)."

            bot_num = sum(1 for p in self.players if p["is_bot"]) + 1
            bot_names = ["بوت كريم", "بوت سامي", "بوت ريم", "بوت طارق"]
            bot_name = bot_names[(bot_num - 1) % len(bot_names)]
            existing = {p["name"] for p in self.players}
            while bot_name in existing:
                bot_num += 1
                bot_name = f"بوت {bot_num}"

            bot = {
                "id": f"bot_{str(uuid.uuid4())[:6]}",
                "name": bot_name,
                "is_bot": True,
                "hand": [],
                "score": 0,
                "round_score": 0,
                "tricks_won": 0,
            }
            self.players.append(bot)
            self._log(f"تمت إضافة {bot_name} إلى الطاولة ({len(self.players)}/4).")
            return bot, None

    def start_game(self, mode="single_kingdom"):
        with self.lock:
            if self.phase != "lobby":
                return False, "اللعبة قيد التشغيل بالفعل."
            if len(self.players) < 4:
                return False, f"يلزم وجود 4 لاعبين لبدء التركس (الموجودون حالياً: {len(self.players)})."

            self.mode = mode if mode in ("single_kingdom", "full_game") else "single_kingdom"
            self.total_kingdoms = 1 if self.mode == "single_kingdom" else 4
            self.kingdoms_completed = 0
            self.available_contracts = list(CONTRACTS.keys())
            self.contract_history = []
            self.result_saved = False
            for p in self.players:
                p["score"] = 0
                p["round_score"] = 0
                p["tricks_won"] = 0

            self._deal_cards(find_seven_hearts=True)
            self.phase = "choose_contract"
            self.turn_idx = self.kingdom_owner_idx
            owner_name = self.players[self.kingdom_owner_idx]["name"]
            mode_label = "مملكة واحدة (5 عقود)" if self.mode == "single_kingdom" else "مباراة كاملة (4 ممالك)"
            self._log(f"بدأت اللعبة ({mode_label})! صاحب 7♥ هو {owner_name} وسيختار العقد الأول.")
            self._schedule_bot_if_needed()
            return True, None

    def _deal_cards(self, find_seven_hearts=False):
        deck = create_deck()
        random.shuffle(deck)
        for i, p in enumerate(self.players):
            hand = sorted(deck[i * 13 : (i + 1) * 13], key=card_sort_key)
            p["hand"] = hand
            p["round_score"] = 0
            p["tricks_won"] = 0
            if find_seven_hearts and "7H" in hand:
                self.kingdom_owner_idx = i
        self.current_trick = []
        self.last_trick = None
        self.tricks_played = 0
        self.trix_layout = {s: [] for s in SUITS}
        self.trix_finish_order = []

    def choose_contract(self, player_id, contract_id):
        with self.lock:
            if self.phase != "choose_contract":
                return False, "ليس وقت اختيار العقد حالياً."
            owner = self.players[self.kingdom_owner_idx]
            if owner["id"] != player_id:
                return False, f"فقط صاحب المملكة ({owner['name']}) يمكنه اختيار العقد."
            if contract_id not in self.available_contracts:
                return False, "هذا العقد غير متاح أو تم لعبه مسبقاً في هذه المملكة."

            self.current_contract = contract_id
            self.available_contracts.remove(contract_id)
            self.phase = "playing"
            self.turn_idx = self.kingdom_owner_idx
            self.current_trick = []
            self.last_trick = None
            self.tricks_played = 0
            self.trix_layout = {s: [] for s in SUITS}
            self.trix_finish_order = []
            for p in self.players:
                p["round_score"] = 0
                p["tricks_won"] = 0

            self._log(f"اختار {owner['name']} عقد: {CONTRACTS[contract_id]['name_ar']}.")
            self._schedule_bot_if_needed()
            return True, None

    def get_legal_moves(self, player_idx):
        if self.phase != "playing" or self.trick_clearing or player_idx != self.turn_idx:
            return []
        hand = self.players[player_idx]["hand"]
        if not hand:
            return []

        if self.current_contract == "trix":
            legal = []
            for c in hand:
                s = card_suit(c)
                v = RANK_VAL[card_rank(c)]
                played_vals = self.trix_layout[s]
                if not played_vals:
                    if v == RANK_VAL["J"]:
                        legal.append(c)
                else:
                    if v == min(played_vals) - 1 or v == max(played_vals) + 1:
                        legal.append(c)
            return legal if legal else ["PASS"]
        else:
            if not self.current_trick:
                return list(hand)
            lead_suit = card_suit(self.current_trick[0]["card"])
            same_suit = [c for c in hand if card_suit(c) == lead_suit]
            return same_suit if same_suit else list(hand)

    def play_card(self, player_id, card):
        with self.lock:
            if self.phase != "playing":
                return False, "لا توجد جولة نشطة حالياً."
            if self.trick_clearing:
                return False, "انتظر لحظة لمشاهدة أوراق اللطشة قبل الدور التالي."
            current_player = self.players[self.turn_idx]
            if current_player["id"] != player_id:
                return False, f"ليس دورك الآن. الدور الحالي لـ {current_player['name']}."

            legal = self.get_legal_moves(self.turn_idx)
            if card not in legal:
                return False, f"الورقة ({card}) غير مسموحة حسب قواعد العقد الحالي."

            if self.current_contract == "trix":
                self._apply_trix_move(self.turn_idx, card)
            else:
                self._apply_trick_move(self.turn_idx, card)

            self._schedule_bot_if_needed()
            return True, None

    def _apply_trix_move(self, p_idx, card):
        player = self.players[p_idx]
        if card == "PASS":
            self._log(f"{player['name']} مرّر الدور (لا توجد ورقة متاحة).")
        else:
            player["hand"].remove(card)
            s = card_suit(card)
            v = RANK_VAL[card_rank(card)]
            self.trix_layout[s].append(v)
            self.trix_layout[s].sort()
            self._log(f"لعب {player['name']} الورقة {card} في التركس.")

            if len(player["hand"]) == 0 and p_idx not in self.trix_finish_order:
                self.trix_finish_order.append(p_idx)
                pos = len(self.trix_finish_order)
                pts = TRIX_SCORES[pos - 1]
                player["round_score"] += pts
                player["score"] += pts
                self._log(f"أنهى {player['name']} أوراقه في المركز #{pos} وحصل على +{pts} نقطة!")

        # التحقق من انتهاء عقد التركس (عند بقاء لاعب واحد أو صفر)
        remaining = [i for i, p in enumerate(self.players) if len(p["hand"]) > 0]
        if len(remaining) <= 1:
            if len(remaining) == 1:
                last_idx = remaining[0]
                self.trix_finish_order.append(last_idx)
                pts = TRIX_SCORES[len(self.trix_finish_order) - 1]
                self.players[last_idx]["round_score"] += pts
                self.players[last_idx]["score"] += pts
                self.players[last_idx]["hand"] = []
                self._log(f"{self.players[last_idx]['name']} حلّ رابعاً وحصل على +{pts} نقطة.")
            self._finish_contract()
            return

        # الانتقال للاعب التالي الذي ما زال لديه أوراق
        nxt = (p_idx + 1) % 4
        while len(self.players[nxt]["hand"]) == 0:
            nxt = (nxt + 1) % 4
        self.turn_idx = nxt

    def _apply_trick_move(self, p_idx, card):
        player = self.players[p_idx]
        player["hand"].remove(card)
        self.current_trick.append({
            "player_idx": p_idx,
            "player_name": player["name"],
            "card": card,
        })

        if len(self.current_trick) < 4:
            self.turn_idx = (p_idx + 1) % 4
            return

        # اكتملت الـ 4 أوراق في اللطشة
        lead_suit = card_suit(self.current_trick[0]["card"])
        winner_entry = max(
            [e for e in self.current_trick if card_suit(e["card"]) == lead_suit],
            key=lambda e: RANK_VAL[card_rank(e["card"])],
        )
        winner_idx = winner_entry["player_idx"]
        winner = self.players[winner_idx]
        winner["tricks_won"] += 1
        self.tricks_played += 1

        trick_cards = [e["card"] for e in self.current_trick]
        penalty = 0
        if self.current_contract == "king_of_hearts":
            if "KH" in trick_cards:
                penalty = -75
        elif self.current_contract == "queens":
            penalty = -25 * sum(1 for c in trick_cards if card_rank(c) == "Q")
        elif self.current_contract == "diamonds":
            penalty = -10 * sum(1 for c in trick_cards if card_suit(c) == "D")
        elif self.current_contract == "ltoosh":
            penalty = -15

        if penalty != 0:
            winner["round_score"] += penalty
            winner["score"] += penalty

        self.last_trick = {
            "cards": list(self.current_trick),
            "winner_name": winner["name"],
            "winner_idx": winner_idx,
            "penalty": penalty,
        }
        pen_txt = f" ({penalty} نقطة)" if penalty != 0 else ""
        self._log(f"أخذ {winner['name']} اللطشة #{self.tricks_played}{pen_txt}.")
        self.turn_idx = winner_idx

        # إبقاء الـ 4 أوراق ظاهرة على الطاولة لفترة قصيرة قبل الانتقال للطشة التالية
        if self.trick_pause_delay <= 0:
            self._finish_trick_clear()
        else:
            self.trick_clearing = True
            self._trick_clear_timer = threading.Timer(self.trick_pause_delay, self._clear_trick_after_pause)
            self._trick_clear_timer.daemon = True
            self._trick_clear_timer.start()

    def _clear_trick_after_pause(self):
        with self.lock:
            if self.phase != "playing" or not self.trick_clearing:
                return
            self._finish_trick_clear()

    def _finish_trick_clear(self):
        self._trick_clear_timer = None
        self.trick_clearing = False
        self.current_trick = []

        # التحقق من انتهاء العقد مبكراً أو بعد 13 لطشة
        if self._is_trick_contract_over():
            self._finish_contract()
        else:
            self._schedule_bot_if_needed()

    def _is_trick_contract_over(self):
        if self.tricks_played >= 13:
            return True
        all_remaining = [c for p in self.players for c in p["hand"]]
        if self.current_contract == "king_of_hearts":
            return "KH" not in all_remaining
        if self.current_contract == "queens":
            return not any(card_rank(c) == "Q" for c in all_remaining)
        if self.current_contract == "diamonds":
            return not any(card_suit(c) == "D" for c in all_remaining)
        return False

    def _finish_contract(self):
        contract_info = CONTRACTS[self.current_contract]
        summary = {
            "contract_id": self.current_contract,
            "contract_name": contract_info["name_ar"],
            "kingdom_owner": self.players[self.kingdom_owner_idx]["name"],
            "round_scores": {p["name"]: p["round_score"] for p in self.players},
        }
        self.contract_history.append(summary)
        self._log(f"انتهى عقد {contract_info['name_ar']}!")

        # هل انتهت المملكة الحالية؟
        if not self.available_contracts:
            self.kingdoms_completed += 1
            if self.kingdoms_completed >= self.total_kingdoms:
                self.phase = "game_over"
                self._save_match_to_disk()
                return
            # الانتقال للمملكة التالية
            self.kingdom_owner_idx = (self.kingdom_owner_idx + 1) % 4
            self.available_contracts = list(CONTRACTS.keys())

        self.phase = "contract_summary"

    def next_contract(self):
        with self.lock:
            if self.phase != "contract_summary":
                return False, "لا يوجد عقد منتهٍ للانتقال منه."
            self._deal_cards(find_seven_hearts=False)
            self.current_contract = None
            self.phase = "choose_contract"
            self.turn_idx = self.kingdom_owner_idx
            owner_name = self.players[self.kingdom_owner_idx]["name"]
            self._log(f"تم توزيع أوراق جديدة. الدور لـ {owner_name} لاختيار العقد التالي.")
            self._schedule_bot_if_needed()
            return True, None

    def finish_and_save_now(self):
        """إنهاء المباراة وحفظ النتيجة الحالية فوراً (مفيد للعرض السريع في المخبر)."""
        with self.lock:
            if self.phase == "lobby" or len(self.players) < 4:
                return False, "ابدأ المباراة أولاً قبل حفظ النتيجة."
            self.phase = "game_over"
            entry = self._save_match_to_disk()
            return True, entry

    def _save_match_to_disk(self):
        if self.result_saved:
            return None
        sorted_players = sorted(self.players, key=lambda p: p["score"], reverse=True)
        winner = sorted_players[0]["name"]
        entry = {
            "match_id": self.game_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "مملكة واحدة (5 عقود)" if self.mode == "single_kingdom" else "مباراة كاملة (4 ممالك)",
            "contracts_played": len(self.contract_history),
            "winner": winner,
            "players": [
                {"name": p["name"], "score": p["score"], "is_bot": p["is_bot"]}
                for p in sorted_players
            ],
        }
        if self.on_save_result:
            self.on_save_result(entry)
        self.result_saved = True
        self._log(f"تم حفظ نتيجة المباراة تلقائياً! الفائز: {winner}.")
        return entry

    # ===================== ذكاء البوت البسيط =====================
    def _schedule_bot_if_needed(self):
        if self.phase not in ("choose_contract", "playing") or self.trick_clearing:
            return
        if not self.players:
            return
        active = self.players[self.turn_idx]
        if not active["is_bot"]:
            return
        if self._bot_timer and self._bot_timer.is_alive():
            return

        if self.bot_delay <= 0:
            threading.Thread(target=self._run_bot_turn, daemon=True).start()
        else:
            self._bot_timer = threading.Timer(self.bot_delay, self._run_bot_turn)
            self._bot_timer.daemon = True
            self._bot_timer.start()

    def _run_bot_turn(self):
        with self.lock:
            # إبطال مرجع المؤقت الحالي فوراً حتى لا يمنع جدولة الدور التالي
            self._bot_timer = None

            if self.phase not in ("choose_contract", "playing"):
                return
            active = self.players[self.turn_idx]
            if not active["is_bot"]:
                return

            if self.phase == "choose_contract":
                choice = random.choice(self.available_contracts)
                self.current_contract = choice
                self.available_contracts.remove(choice)
                self.phase = "playing"
                self.turn_idx = self.kingdom_owner_idx
                self._log(f"اختار {active['name']} عقد: {CONTRACTS[choice]['name_ar']}.")
            elif self.phase == "playing":
                legal = self.get_legal_moves(self.turn_idx)
                if not legal:
                    return
                card = self._choose_bot_card(legal)
                if self.current_contract == "trix":
                    self._apply_trix_move(self.turn_idx, card)
                else:
                    self._apply_trick_move(self.turn_idx, card)

            self._schedule_bot_if_needed()

    def _choose_bot_card(self, legal):
        if legal == ["PASS"]:
            return "PASS"
        if self.current_contract == "trix":
            return legal[0]
        # في عقود التجنب: يفضل البوت رمي الورقة الأصغر عند بدء اللطشة أو التخلص من الأوراق الخطرة عند عدم وجود نفس النوع
        if not self.current_trick:
            return min(legal, key=lambda c: RANK_VAL[card_rank(c)])
        lead_suit = card_suit(self.current_trick[0]["card"])
        if card_suit(legal[0]) != lead_suit:
            if "KH" in legal:
                return "KH"
            queens = [c for c in legal if card_rank(c) == "Q"]
            if queens:
                return queens[0]
            return max(legal, key=lambda c: RANK_VAL[card_rank(c)])
        return min(legal, key=lambda c: RANK_VAL[card_rank(c)])

    def get_state_for(self, player_id=None):
        with self.lock:
            my_idx = None
            for i, p in enumerate(self.players):
                if p["id"] == player_id:
                    my_idx = i
                    break

            players_public = []
            for i, p in enumerate(self.players):
                players_public.append({
                    "index": i,
                    "name": p["name"],
                    "is_bot": p["is_bot"],
                    "score": p["score"],
                    "round_score": p["round_score"],
                    "tricks_won": p["tricks_won"],
                    "cards_count": len(p["hand"]),
                    "is_owner": i == self.kingdom_owner_idx and self.phase != "lobby",
                    "is_turn": i == self.turn_idx and self.phase in ("choose_contract", "playing"),
                    "is_me": i == my_idx,
                })

            trix_layout_named = {
                s: [RANKS[v - 2] for v in vals]
                for s, vals in self.trix_layout.items()
            }

            return {
                "game_id": self.game_id,
                "phase": self.phase,
                "mode": self.mode,
                "kingdoms_completed": self.kingdoms_completed,
                "total_kingdoms": self.total_kingdoms,
                "kingdom_owner_idx": self.kingdom_owner_idx,
                "turn_idx": self.turn_idx,
                "current_contract": CONTRACTS.get(self.current_contract) if self.current_contract else None,
                "available_contracts": [CONTRACTS[c] for c in self.available_contracts],
                "players": players_public,
                "my_index": my_idx,
                "my_hand": list(self.players[my_idx]["hand"]) if my_idx is not None else [],
                "legal_moves": self.get_legal_moves(my_idx) if my_idx is not None else [],
                "current_trick": list(self.current_trick),
                "last_trick": self.last_trick,
                "trick_clearing": self.trick_clearing,
                "tricks_played": self.tricks_played,
                "trix_layout": trix_layout_named,
                "contract_history": list(self.contract_history),
                "action_log": list(self.action_log),
                "result_saved": self.result_saved,
            }
