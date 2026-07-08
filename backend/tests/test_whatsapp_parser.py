from app.ingestion.whatsapp_parser import parse_whatsapp_export


def test_android_export_multiline_and_system_messages():
    raw = """01/07/2026, 09:15 - Rohan: Need a website invoice of 15000 rupees
with hosting included
01/07/2026, 09:16 - Messages and calls are end-to-end encrypted
01/07/2026, 09:17 - Aisha: Sure, I will send it today
01/07/2026, 09:18 - Rohan: <Media omitted>"""

    parsed = parse_whatsapp_export(raw)

    assert parsed["message_count"] == 2
    assert parsed["participants"] == ["Aisha", "Rohan"]
    assert "with hosting included" in parsed["transcript"]
    assert "end-to-end encrypted" not in parsed["transcript"]
    assert "<Media omitted>" not in parsed["transcript"]


def test_ios_export_with_seconds():
    raw = "01/07/2026, 09:15:30: Rohan: Please create the project\n"

    parsed = parse_whatsapp_export(raw)

    assert parsed["message_count"] == 1
    assert parsed["messages"][0]["sender"] == "Rohan"
    assert parsed["messages"][0]["timestamp"] == "2026-07-01T09:15:30"
