import unittest

from src.agents import CloseReason, run_bilateral


INSTRUCTION = "Instruction: Compare two synthetic records.\nInput: Use evidence E1."
SOLUTION = "Solution: Both records have known IDs.\nNext request."
DONE = "<CAMEL_TASK_DONE>"


class BilateralTests(unittest.TestCase):
    def run_script(self, messages, **limits):
        pending = iter(messages)
        turns = []

        def reply(turn):
            turns.append(turn)
            return next(pending)

        result = run_bilateral(
            reply, task={"request_id": "synthetic"}, evidence={"ids": ["E1"]},
            **({"max_calls": 9, "max_seconds": 10} | limits),
        )
        return result, turns

    def test_bilateral_history_and_exact_local_close(self):
        result, turns = self.run_script([INSTRUCTION, SOLUTION, DONE], max_pairs=1)
        self.assertEqual(result.reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result.pairs, result.calls), (1, 3))
        self.assertEqual([turn.role for turn in turns], ["coordinator", "analyst", "coordinator"])
        self.assertEqual([m.content for m in result.history], [INSTRUCTION, SOLUTION, DONE])
        self.assertEqual(turns[1].history[0].content, INSTRUCTION)
        self.assertEqual(turns[2].evidence, {"ids": ["E1"]})
        self.assertTrue(turns[2].close_only)

    def test_two_completed_pairs_remain_local_to_the_session(self):
        follow_up = "Instruction: Check the remaining constraint.\nInput: Use evidence E2."
        follow_up_solution = "Solution: The second constraint is not evidenced.\nNext request."
        result, _ = self.run_script([INSTRUCTION, SOLUTION, follow_up, follow_up_solution, DONE])
        self.assertEqual((result.reason, result.pairs, result.calls), (CloseReason.LOCAL_CLOSE, 2, 5))
        self.assertEqual([m.content for m in result.history],
                         [INSTRUCTION, SOLUTION, follow_up, follow_up_solution, DONE])

    def test_two_pair_smoke_does_not_accept_early_close(self):
        result, _ = self.run_script([INSTRUCTION, SOLUTION, DONE, DONE], min_pairs=2)
        self.assertEqual((result.reason, result.pairs), (CloseReason.INVALID_FORMAT, 1))
        self.assertNotIn(DONE, [m.content for m in result.history])

    def test_wrong_role_message_is_retried_once_and_not_admitted(self):
        malformed = "Solution: Coordinator should not produce solutions.\nNext request."
        result, turns = self.run_script([malformed, INSTRUCTION, DONE, SOLUTION])
        self.assertEqual(result.reason, CloseReason.INVALID_FORMAT)
        self.assertEqual((result.pairs, result.calls), (0, 3))
        self.assertEqual([turn.retry for turn in turns], [False, True, False])
        self.assertEqual([m.content for m in result.history], [INSTRUCTION])

    def test_malformed_analyst_message_is_retried_on_same_role(self):
        result, turns = self.run_script([INSTRUCTION, "Solution: Missing ending.", SOLUTION, DONE])
        self.assertEqual(result.reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result.pairs, result.calls), (1, 4))
        self.assertEqual([turn.role for turn in turns], ["coordinator", "analyst", "analyst", "coordinator"])
        self.assertTrue(turns[2].retry)

    def test_empty_or_inexact_close_is_not_accepted(self):
        for message in (DONE, f"{DONE}\nextra"):
            with self.subTest(message=message):
                result, _ = self.run_script([message, message])
                self.assertEqual(result.reason, CloseReason.INVALID_FORMAT)
                self.assertEqual(result.history, ())

    def test_normalized_repetition_stops_without_accepting_duplicate(self):
        result, turns = self.run_script([INSTRUCTION, SOLUTION, INSTRUCTION.lower().replace("two ", "two   ")])
        self.assertEqual(result.reason, CloseReason.REPEATED_MESSAGE)
        self.assertEqual((result.pairs, len(turns), len(result.history)), (1, 3, 2))

    def test_call_limit_retains_completed_pair_without_sending_close_request(self):
        result, turns = self.run_script([INSTRUCTION, SOLUTION], max_calls=2)
        self.assertEqual(result.reason, CloseReason.CALL_LIMIT)
        self.assertEqual((result.pairs, result.calls, len(turns)), (1, 2, 2))

    def test_pair_limit_allows_only_a_close(self):
        another = "Instruction: Compare a third record.\nInput: Use evidence E2."
        result, turns = self.run_script([INSTRUCTION, SOLUTION, another], max_pairs=1)
        self.assertEqual(result.reason, CloseReason.PAIR_LIMIT)
        self.assertEqual((result.pairs, result.calls, len(result.history)), (1, 3, 2))
        self.assertTrue(turns[-1].close_only)

    def test_elapsed_deadline_never_admits_a_late_result(self):
        now = [0.0]
        deadlines = []

        def reply(turn):
            deadlines.append(turn.remaining_seconds)
            now[0] = 1.0
            return INSTRUCTION

        result = run_bilateral(reply, task={}, evidence={}, max_calls=3,
                               max_seconds=1, clock=lambda: now[0])
        self.assertEqual(result.reason, CloseReason.TIME_LIMIT)
        self.assertEqual(result.calls, 1)
        self.assertEqual(result.history, ())
        self.assertEqual(deadlines, [1.0])

    def test_failed_call_is_counted_and_raw_error_is_not_returned(self):
        def reply(turn):
            raise RuntimeError("synthetic-private-diagnostic")

        result = run_bilateral(reply, task={}, evidence={}, max_calls=3, max_seconds=1)
        self.assertEqual((result.reason, result.calls), (CloseReason.TURN_FAILED, 1))
        self.assertEqual(result.history, ())
        self.assertNotIn("synthetic-private-diagnostic", repr(result))
