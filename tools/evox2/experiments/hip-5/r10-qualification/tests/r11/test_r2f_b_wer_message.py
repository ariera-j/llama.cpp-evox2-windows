"""Check WER message identity against recorded R2E events."""
from test_r2f_a_wer_repost import EventAudit, KnownWerRepostTests


class WerMessageTests(KnownWerRepostTests):
    def assert_message_holds(self, event):
        rows = EventAudit({"System": 73526, "Application": 48292}).ingest(
            self._wrap_delta(app_records=[event])
        )
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "indeterminate_wer")

    def test_store_path_suffix(self):
        event = self._sample_wer_event()
        lines = event["message"].split("\r\n")
        path_index = lines.index("These files may be available here:") + 1
        lines[path_index] += "-different"
        event["message"] = "\r\n".join(lines)
        self.assert_message_holds(event)

    def test_conflicting_duplicate_p1(self):
        event = self._sample_wer_event()
        event["message"] = event["message"].replace("P1: 1cc\r\n", "P1: 1cc\r\nP1: 141\r\n")
        self.assert_message_holds(event)

    def test_other_duplicate_message_identifiers(self):
        for label in ("Event Name:", "P1:", "Report Id:", "These files may be available here:"):
            with self.subTest(label=label):
                event = self._sample_wer_event()
                lines = event["message"].split("\r\n")
                index = next(i for i, line in enumerate(lines) if line.startswith(label))
                end = index + (3 if label == "These files may be available here:" else 1)
                lines.extend(lines[index:end])
                event["message"] = "\r\n".join(lines)
                self.assert_message_holds(event)
