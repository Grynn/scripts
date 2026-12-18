"""Unit tests for otp. Run: uv run --with pytest pytest otp/test_otp.py -q

Every code, amount, account, phone number, PAN and GSTIN below is invented. Nothing here reads
~/Library/Messages, calls gog or wacli, or sends anything.
"""
import importlib.machinery
import importlib.util
import os
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    loader = importlib.machinery.SourceFileLoader("otp_under_test", os.path.join(HERE, "otp"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


otp = load()


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """A clean run: no codes or confirmations seen, log lines recorded instead of written."""
    lines = []
    monkeypatch.setattr(otp, "LOG", None)
    monkeypatch.setattr(otp, "CODES", set())
    monkeypatch.setattr(otp, "CONFIRMED", set())
    monkeypatch.setattr(otp, "ACTIVE", list(otp.PROFILES))
    monkeypatch.setattr(otp, "log", lambda level, event, **f: lines.append((level, event, f)))
    return lines


def item(portal, body, source="sms", subject=""):
    where = {"source": source, "id": 1, "sender": "XX-TEST-S", "received_at": "2026-01-01T00:00:00+05:30"}
    return otp.to_item(portal, source, body, subject, where, time.time())


def code_of(portal, body):
    match = otp.PROFILES[portal]["otp"].search(body)
    return next((g for g in match.groups() if g), None) if match else None


def last(lines):
    level, event, fields = lines[-1]
    return level, event, fields.get("reason") or fields.get("kind")


# -- importing and logging

def test_log_without_a_log_file_does_not_crash(capsys):
    module = load()  # the real log(), LOG is None until main opens the file
    module.log("INFO", "heartbeat", polls=1)
    assert "event=heartbeat" in capsys.readouterr().out


# -- sources: --source all, defaults, banks only when named

def test_all_is_the_government_sources_without_banks():
    assert otp.sources_from(["all"]) == ["mca", "gst", "incometax", "aadhaar"]
    assert "hdfc" not in otp.sources_from(["all"]) and "icici" not in otp.sources_from(["all"])


def test_banks_only_when_named():
    assert otp.sources_from(["hdfc"]) == ["hdfc"]
    assert otp.sources_from(["all", "icici"]) == ["mca", "gst", "incometax", "aadhaar", "icici"]
    assert otp.sources_from(["icici", "gst"]) == ["gst", "icici"]  # PROFILES order


def test_government_group_and_default_active():
    assert otp.GOVERNMENT == ["mca", "gst", "incometax", "aadhaar"]
    assert load().ACTIVE == otp.GOVERNMENT


def test_source_is_an_alias_of_kind():
    ap = otp.build_parser()
    assert ap.parse_args(["--kind", "gst", "--source", "hdfc"]).kind == ["gst", "hdfc"]
    assert ap.parse_args(["--source", "all"]).kind == ["all"]
    assert ap.parse_args([]).kind is None
    with pytest.raises(SystemExit):
        ap.parse_args(["--source", "sbi"])


def test_choose_sources_at_start(monkeypatch):
    picked = []
    monkeypatch.setattr(otp, "pick_sources", lambda marked=(): picked.append(list(marked)) or ["gst", "hdfc"])
    assert otp.choose_sources(["all"], interactive=True) == otp.GOVERNMENT and picked == []
    assert otp.choose_sources(None, interactive=False) == otp.GOVERNMENT and picked == []
    assert otp.choose_sources(None, interactive=True) == ["gst", "hdfc"]
    assert picked == [otp.GOVERNMENT]  # banks listed but not pre-marked
    monkeypatch.setattr(otp, "pick_sources", lambda marked=(): [])
    assert otp.choose_sources(None, interactive=True) == []  # cancelled: main exits "nothing started"


def test_sources_picker_lists_banks_with_descriptions_and_marks_government(monkeypatch):
    seen = {}
    monkeypatch.setattr(otp, "fzf_pick", lambda items, prompt, header, marked=(): seen.update(
        items=items, prompt=prompt, marked=list(marked)) or [])
    otp.pick_sources(marked=otp.GOVERNMENT)
    assert list(seen["items"]) == list(otp.PROFILES)
    assert seen["items"]["hdfc"].startswith("HDFC") and "OTPs only" in seen["items"]["hdfc"]
    assert seen["marked"] == otp.GOVERNMENT and seen["prompt"] == "otp sources"


def test_status_bar_hint(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "get_terminal_size", lambda fallback=None: os.terminal_size((200, 24)))
    assert "s sources  d destinations  t time  Ctrl-C stop" in otp.Console.status(None)
    monkeypatch.setattr(shutil, "get_terminal_size", lambda fallback=None: os.terminal_size((40, 24)))
    assert len(otp.Console.status(None)) <= 39 + len("\x1b[7m\x1b[0m")


def test_help_mentions_the_new_vocabulary():
    doc = otp.__doc__
    for word in ("hdfc", "icici", "--source", "destination", "kind=otp|confirmation|notice", "duplicate",
                 "never part of \"all\""):
        assert word in doc


def test_menu_keys_and_aliases():
    assert otp.menu_key(b"s") == b"s" and otp.menu_key(b"d") == b"d" and otp.menu_key(b"t") == b"t"
    assert otp.menu_key(b"r") == b"d" and otp.menu_key(b"k") == b"s"
    assert otp.menu_key(b"x") is None and otp.menu_key(b"\x1b") is None


# -- senders

@pytest.mark.parametrize("sender", ["HDFCBK-S", "HDFCBK-T", "AD-HDFCBK-S", "JM-HDFCBK-T", "VM-HDFCBK-S"])
def test_hdfc_senders(sender):
    assert otp.PROFILES["hdfc"]["sms_sender"].match(sender)


@pytest.mark.parametrize("sender", ["HDFCBK", "HDFCSC-S", "HDFCBN-S", "VM-HDFCSC-T", "XHDFCBK-S"])
def test_hdfc_senders_refused(sender):
    assert not any(otp.PROFILES[p]["sms_sender"].match(sender) for p in otp.PROFILES)


@pytest.mark.parametrize("sender", ["ICICIO-S", "VM-ICICIO-S", "ICICIT-S", "AD-ICICIB-T"])
def test_icici_senders(sender):
    assert otp.PROFILES["icici"]["sms_sender"].match(sender)


@pytest.mark.parametrize("sender", ["ICICIB", "ICICI-S", "ICICIBK-S"])
def test_icici_senders_refused(sender):
    assert not otp.PROFILES["icici"]["sms_sender"].match(sender)


# -- HDFC OTPs

HDFC_OTPS = [
    "OTP is 482913 for txn of INR 512.40 at SOMEMERCHANT on HDFC Bank card ending 4321. "
    "Valid till  14:05. Do not share OTP for security reasons",
    "OTP is 482913 for txn of EUR 12.99 at SOMEMERCHANT on HDFC Bank card ending 4321. Valid till  14:05. "
    "Do not share OTP for security reasons",
    "OTP is 482913 for txn of USD 20.00 at SOMEMERCHANT on HDFC Bank card ending 4321. Valid till  14:05. "
    "Do not share OTP for security reasons",
    "482913 is your OTP for payment of Rs.12345.67 to GSTCOLLECTIONS via HDFC Bank NetBanking. \n"
    "NEVER share OTP \nNot you?Call 18000000000",
    "482913 is your OTP for payment of Rs.12345 to GSTCOLLECTIONS via HDFC Bank NetBanking. \n"
    "NEVER share OTP \nNot you?Call 18000000000",
    "482913 is your OTP for service - Login request on HDFC Bank MyCards. Valid for 5 mins. "
    "Never share OTP @mycards.hdfc.bank.in 1234567",
    "482913 is your OTP from HDFC Bank.\nNEVER share OTP",
    "482913 is your OTP to transfer Rs.1,23,456.78 from HDFC Bank A/c XX1234 to XX5678.\n"
    "NEVER share OTP\nNot you?Call 18000000000",
    "482913 is your OTP to verify your mobile number for HDFC Bank Update KYC request.\nValid for 5 min.\n"
    "Never share OTP",
    "482913 is your OTP to set 4 digit UPI PIN.Please do not share this OTP with anyone. "
    "Not You? Call 18000000000 or SMS BLOCK UPI to 9000000000 - HDFC Bank",
    "482913 is your OTP to modify limit settings on HDFC Bank Credit Card XX4321 via Online Banking.\n"
    "NEVER share OTP.\nNot you? Call 18000000000",
    "482913 is your OTP for your HDFC Bank NetBanking transaction.\nNever share OTP\nNot you?Call 18000000000",
    "482913 is your OTP for Primary Card PIN change on HDFC Bank MyCards. Valid for 5 mins. "
    "Never share your OTP with anyone. @mycards.hdfc.bank.in 1234567",
    "482913 is your OTP for the HDFC Bank Merchant Mandate Portal Login. Valid for 5 mins. DO NOT Share.",
    "To keep your HDFC Bank NetBanking experience secure, request you to verify your identity."
    "OTP to login is 482913.Never share OTP.\nNot You?Call us on 18000000000",
    "482913 is your OTP to regenerate IPIN to access your HDFC Bank A/c.\nNEVER share OTP\n"
    "Not you?Call 18000000000",
    "482913 is your OTP for requested service on HDFC Bank TokenPortal. Valid for 5 mins. Never share OTP.",
]
HDFC_MAILS = [
    " Greetings from HDFC Bank! 482913 is the OTP for the transaction of INR 2500.00 at SOMEMERCHANT "
    "initiated using your HDFC Bank Card ending 4321. This OTP is valid for 10 minutes. Do not share it. ",
    " Dear SOMEONE, 482913 is your OTP to verify your mobile number for Update KYC in HDFC Bank. "
    "Valid for 5 mins. Never share OTP. ",
]
WARNINGS = ("share", "not you", "valid", "disclose", "secret", "bank never")


@pytest.mark.parametrize("body", HDFC_OTPS + HDFC_MAILS)
def test_hdfc_otp_matches(body):
    assert code_of("hdfc", body) == "482913"


@pytest.mark.parametrize("body", HDFC_OTPS + HDFC_MAILS)
def test_hdfc_forwarded_sentence(body, fresh):
    label, text, inline = item("hdfc", body)
    assert label == "HDFC sms" and inline is False
    assert "482913" in text and len(text) <= otp.MAX_BANK_TEXT
    assert not any(w in text.lower() for w in WARNINGS), text
    assert "\n" not in text
    assert "482913" in otp.CODES
    assert last(fresh) == ("INFO", "message_detected", "otp")
    assert "482913" not in str(fresh[-1][2])  # body_masked hides the code


def test_hdfc_example_from_the_brief():
    body = ("482913 is your OTP for payment of Rs.36000.00 to GSTCOLLECTIONS via HDFC Bank NetBanking. \n"
            "NEVER share OTP \nNot you?Call 18000000000")
    _, text, _ = item("hdfc", body)
    assert f"HDFC sms: {text}" == ("HDFC sms: 482913 is your OTP for payment of Rs.36000.00 to GSTCOLLECTIONS "
                                   "via HDFC Bank NetBanking.")


@pytest.mark.parametrize("body,expected", [
    (HDFC_OTPS[0], "OTP is 482913 for txn of INR 512.40 at SOMEMERCHANT on HDFC Bank card ending 4321."),
    (HDFC_OTPS[7], "482913 is your OTP to transfer Rs.1,23,456.78 from HDFC Bank A/c XX1234 to XX5678."),
    (HDFC_OTPS[9], "482913 is your OTP to set 4 digit UPI PIN."),
    (HDFC_OTPS[14], "To keep your HDFC Bank NetBanking experience secure, request you to verify your identity."
                    "OTP to login is 482913."),
    (HDFC_MAILS[0], "482913 is the OTP for the transaction of INR 2500.00 at SOMEMERCHANT initiated using "
                    "your HDFC Bank Card ending 4321."),
    (HDFC_MAILS[1], "482913 is your OTP to verify your mobile number for Update KYC in HDFC Bank."),
])
def test_hdfc_forwarded_text_exact(body, expected):
    assert otp.bank_text(body, "482913") == expected


def test_bank_text_drops_a_dangling_stub_but_not_an_amount():
    assert otp.bank_text("482913 is your OTP to set 4 digit UPI PIN.Kindly do not share this OTP", "482913") == (
        "482913 is your OTP to set 4 digit UPI PIN.")
    assert otp.bank_text("OTP is 482913 for txn of INR 512.40 at SOMEMERCHANT Valid till 14:05", "482913") == (
        "OTP is 482913 for txn of INR 512.40 at SOMEMERCHANT")


def test_bank_text_cap_keeps_the_code():
    body = "482913 is your OTP for " + "a very long purpose " * 30 + ". Never share OTP"
    text = otp.bank_text(body, "482913")
    assert len(text) <= otp.MAX_BANK_TEXT and text.startswith("482913")


HDFC_NOT_OTPS = [
    "Rs.250 without OTP/PIN HDFC Bank Card x4321 At SOMEMERCHANT On 2026-01-02:10:11:12.Not U? "
    "Block&Reissue:Call 18000000000/SMS BLOCK CC 4321 to 9000000000",
    "UPI Activated!\nYou've linked your Bank A/c to UPI on Google Pay.\nNEVER share OTP, PIN, card info.\n- HDFC Bank",
    "HDFC Bank auto-debit not scheduled!\nTataPower Bill 123456789012 of Rs. 23456.78 via SmartPay\n"
    "(OTP not shared for bill above RBI limit)\nPay manually",
    "Successful: HDFC Bank e-KYC OTP Auth on Aadhaar XX1234 for Update KYC on 02-01-2026,10:11 "
    "Auth Code: 0a1b2c3d4e5f60718293a4b5c6d7e8f9",
    "Transaction failed! Reason: Incorrect OTP Please re-initiate with correct OTP. "
    "Not you?Call HDFC Bank PhoneBanking at 18000000000",
    "Spent Rs.250 On HDFC Bank Card 4321 At SOMEMERCHANT On 2026-01-02:10:11:12",
    "Available Bal in HDFC Bank A/c XX1234 as on yesterday:01-JAN-26 INR 123456.78",
    "Payment Successful! Rs. 12345 to GSTCOLLECTIONS via HDFC Bank NetBanking",
    "Sent Rs.250.00\nFrom HDFC Bank A/C *1234\nTo SOMEONE\nOn 02/01/26\nRef 123456789012",
    "A charge just happened on your Credit Card without OTP",
]


@pytest.mark.parametrize("body", HDFC_NOT_OTPS)
def test_hdfc_alerts_are_not_otps(body, fresh):
    assert code_of("hdfc", body) is None
    assert item("hdfc", body) is None
    level, event, reason = last(fresh)
    assert (level, event, reason) == ("INFO", "message_skipped", "not_otp")
    assert not any(ch.isdigit() for ch in fresh[-1][2]["body_masked"])


def test_hdfc_alert_mail_with_otp_subject_is_skipped(fresh):
    assert item("hdfc", " Dear Customer, Rs.250 was spent on your card ending 4321 at SOMEMERCHANT. ",
                source="email", subject="A charge just happened on your Credit Card without OTP") is None
    assert last(fresh)[2] == "not_otp"


# -- ICICI OTPs

ICICI_OTPS = [
    "517204 is the OTP for logging in to Corporate Internet Banking for your ICICI Bank Corporate ID SOMEID. "
    "OTPs are SECRET. DO NOT disclose",
    "517204 is the OTP for Tax Payment of Rs 1,23,456. OTPs are SECRET. DO NOT disclose-ICICI Bank.",
    "517204 is OTP for NEFT txn of INR 123456.78 from ICICI Bank Acc XX123 to SOMEPAYEE-XX456."
    "OTPs are secret. DO NOT disclose",
    "517204 is OTP for fund transfer txn of INR 123456.78 from ICICI Bank Acc XX123 to SOMEPAYEE-XX456."
    "OTPs are secret. DO NOT disclose",
    "517204 is OTP for IMPS txn of INR 1234.00 from ICICI Bank Acc XX123 to SOMEPAYEE-XX456."
    "OTPs are secret. DO NOT disclose",
    "517204 is your OTP to reset UPI PIN through Aadhar Number for ICICI Bank Savings Account XXX123. "
    "DO NOT SHARE THE OTP WITH ANYONE. BANK NEVER CALLS TO VERIFY IT.",
    "517204 is the OTP to generate ICICI Bank CIB Login Password. OTPs are SECRET. DO NOT disclose",
    "517204 is the OTP to pay MCGM PROPERTY TAX, a sum of Rs 123456.78. OTPs are SECRET. "
    "DO NOT disclose it to anyone. ICICI Bank NEVER asks for OTP.",
    "517204 is the OTP to confirm/delete SOMEONE as a Payee for ICICI Bank CIB. OTPs are secret. DO NOT disclose",
]


@pytest.mark.parametrize("body", ICICI_OTPS)
def test_icici_otp_matches_and_forwards_the_sentence(body):
    assert code_of("icici", body) == "517204"
    label, text, inline = item("icici", body)
    assert label == "ICICI sms" and not inline
    assert text.startswith("517204 is") and not any(w in text.lower() for w in WARNINGS), text
    assert "517204" in otp.CODES


def test_icici_amount_dots_kept():
    assert otp.bank_text(ICICI_OTPS[2], "517204") == (
        "517204 is OTP for NEFT txn of INR 123456.78 from ICICI Bank Acc XX123 to SOMEPAYEE-XX456.")
    assert otp.bank_text(ICICI_OTPS[7], "517204") == (
        "517204 is the OTP to pay MCGM PROPERTY TAX, a sum of Rs 123456.78.")


@pytest.mark.parametrize("body", [
    "Google Pay registration is initiated for your ICICI Bank account. Card details/OTP/CVV are SECRET. "
    "Not you? call 18000000000",
    "Your ICICI Bank Net Banking login password has been changed on 02-Jan-26 at 10:11. Not you? Call 18000000000",
    "ICICI Bank Acct XX123 debited for Rs 1234.56 on 02-Dec-26; SOMEONE credited. UPI:123456789012.",
])
def test_icici_alerts_are_not_otps(body, fresh):
    assert code_of("icici", body) is None
    assert item("icici", body) is None
    assert last(fresh) == ("INFO", "message_skipped", "not_otp")


# -- sources without mail (ICICI)

def test_icici_has_no_email_domain_and_is_never_searched(monkeypatch):
    calls = []
    monkeypatch.setattr(otp, "run", lambda cmd, timeout: calls.append(cmd) or '{"messages": []}')
    monkeypatch.setattr(otp, "ACTIVE", ["icici"])
    assert otp.email_ids(0) == []
    assert calls == []
    monkeypatch.setattr(otp, "ACTIVE", ["icici", "hdfc"])
    otp.email_ids(0)
    assert len(calls) == 1 and "hdfcbank.bank.in" in calls[0][4] and "None" not in calls[0][4]


def test_preflight_gmail_check_still_runs_with_only_icici(monkeypatch):
    calls = []

    def fake_run(cmd, timeout):
        calls.append(cmd)
        if cmd[1] == "gmail":
            return '{"messages": [{"id": "m1"}]}'
        return '{"data": {"authenticated": true, "store": {}}}'

    monkeypatch.setattr(otp, "run", fake_run)
    monkeypatch.setattr(otp, "max_rowid", lambda: 7)
    monkeypatch.setattr(otp, "ACTIVE", ["icici"])
    rowid, seen = otp.preflight(time.time())
    assert rowid == 7 and seen == {"m1"}
    assert any(c[1] == "gmail" for c in calls)


def test_email_for_icici_never_matches_a_source(monkeypatch, fresh):
    raw = {"message": {"internalDate": str(int(time.time() * 1000)), "payload": {"headers": [
        {"name": "From", "value": "someone@example.com"}, {"name": "Subject", "value": "hello"},
        {"name": "Authentication-Results", "value": "mx.google.com; dmarc=pass header.from=example.com"}]}},
        "body": "517204 is the OTP"}
    monkeypatch.setattr(otp, "run", lambda cmd, timeout: __import__("json").dumps(raw))
    monkeypatch.setattr(otp, "ACTIVE", ["icici"])
    assert otp.email_item("m1", 0) is None
    assert last(fresh) == ("WARN", "message_skipped", "dmarc_fail")


def test_hdfc_mail_passes_dmarc_and_forwards(monkeypatch):
    raw = {"message": {"internalDate": str(int(time.time() * 1000)), "payload": {"headers": [
        {"name": "From", "value": "HDFC Bank <alerts@hdfcbank.bank.in>"}, {"name": "Subject", "value": "OTP"},
        {"name": "Authentication-Results",
         "value": "mx.google.com; dmarc=pass (p=REJECT) header.from=hdfcbank.bank.in"}]}},
        "body": "<p>Greetings from HDFC Bank!</p><p>482913 is the OTP for the transaction of INR 99.00 at "
                "SOMEMERCHANT initiated using your HDFC Bank Card ending 4321.</p><p>Do not share it.</p>"}
    monkeypatch.setattr(otp, "run", lambda cmd, timeout: __import__("json").dumps(raw))
    monkeypatch.setattr(otp, "ACTIVE", ["icici", "hdfc"])
    label, text, inline = otp.email_item("m1", 0)
    assert label == "HDFC email" and not inline
    assert text == ("482913 is the OTP for the transaction of INR 99.00 at SOMEMERCHANT initiated using "
                    "your HDFC Bank Card ending 4321.")


# -- government OTPs keep working, as bare codes

@pytest.mark.parametrize("portal,body,code", [
    ("mca", "Your OTP to login to the MCA21 portal is 4821. OTP is valid for 30 minutes.", "4821"),
    ("gst", "OTP for authentication using EVC is 4C1F9A. Do not share it with anyone. GSTN", "4C1F9A"),
    ("gst", "Your One Time Password (OTP) for Electronic Verification of the Form is 4C1F9A.", "4C1F9A"),
    ("incometax", "Your OTP for Contact details verification is 305182.", "305182"),
    ("aadhaar", "305182 is OTP for Aadhaar (XX1234) (valid for 10 mins) at Dir of Income Tax. "
                "Do not share. -UIDAI", "305182"),
])
def test_government_otps_stay_bare_codes(portal, body, code, fresh):
    assert code_of(portal, body) == code
    label, text, inline = item(portal, body)
    assert text == code and inline is True
    assert last(fresh) == ("INFO", "message_detected", "otp")


def test_mca_notice_still_forwarded():
    label, text, inline = item("mca", "Dear User, your SRN AB1234567 is approved. Regards, MCA")
    assert (label, text, inline) == ("MCA sms", "Dear User, your SRN AB1234567 is approved.", False)


def test_mca_otp_valid_sentence_is_not_a_code():
    assert code_of("mca", "Your OTP is valid for 30 minutes.") is None


def test_forward_text_layout():
    found = [("GST sms", "4C1F9A", True), ("HDFC sms", "482913 is your OTP from HDFC Bank.", False),
             ("Aadhaar sms", "305182", True), ("GST email", "Intimation: text", False)]
    assert otp.forward_text(found) == ("GST sms: 4C1F9A Aadhaar sms: 305182\n"
                                       "HDFC sms: 482913 is your OTP from HDFC Bank.\n"
                                       "GST email: Intimation: text")


def test_bank_code_is_masked_in_logs():
    item("hdfc", HDFC_OTPS[3])
    assert "482913" not in otp.mask("sent: 482913 is your OTP")


# -- GST confirmations

GST_SMS_CONFIRMS = [
    "Your GSTR1 for 112026 is filed successfully and acknowledged vide ARN is AA271125123456J. "
    "Please use this ARN to track the status of your application. GSTN",
    "Your, 27ABCDE1234F1Z5, GSTR3B for tax period 112026 is filed successfully and ARN is AB271125654321T. "
    "Please use this ARN to track the status of your return. GSTN",
    "Transaction Ref. 123456789012345 of Rs. 23456 against CPIN 26012345678901 is successful on "
    "02/12/2026, 10:11:12. GSTN",
    "Transaction Ref. 123456789012345 of Rs. 23456 against CPIN 26012345678901 failed on "
    "02/12/2026, 10:11:12. GSTN",
]


@pytest.mark.parametrize("body", GST_SMS_CONFIRMS)
def test_gst_sms_confirmations_forwarded_whole(body, fresh):
    label, text, inline = item("gst", body)
    assert label == "GST sms" and not inline
    assert text == " ".join(body.split())
    assert last(fresh) == ("INFO", "message_detected", "confirmation")


GST_MAILS = [
    ("Intimation of ARN generated on submission of Return of Outward Supplies - GSTR1",
     "Goods and Services Tax Acknowledgement Reference Number(ARN) AA271125123456X You have filed the Return/ "
     "Statement successfully and the particulars are given as under: GSTIN :27ABCDE1234F1Z5 Tax period :112026 "
     "Name : SOMEONE Return type : GSTR1 Date of filing : 02/12/2026 " + "Footer text. " * 40),
    ("Acknowledgment (ARN) on filing of GSTR-3B",
     "Acknowledgement Reference Number (ARN) AC271125123456Y You have filed the return successfully and the "
     "particulars are given as under: GSTIN :27ABCDE1234F1Z5 Tax period :112026"),
    ("Transaction Alert: GSTIN/ Temporary ID: 27ABCDE1234F1Z5",
     "Dear Taxpayer, Transaction of Rs. 23456 on 02/12/2026 against CPIN 26012345678901 dated 02/12/2026 has "
     "been credited to your Electronic Cash Ledger. Thanks, GSTN"),
    ("Transaction Alert: GSTIN/ Temporary ID: 27ABCDE1234F1Z5",
     "Dear Taxpayer, Transaction of Rs. 23456 on 02/12/2026 against CPIN 26012345678901 dated 02/12/2026 "
     "is unsuccessful. Thanks, GSTN"),
]


@pytest.mark.parametrize("subject,body", GST_MAILS)
def test_gst_mail_confirmations_forwarded_as_excerpt(subject, body, fresh):
    label, text, inline = item("gst", body, source="email", subject=subject)
    assert label == "GST email" and not inline
    assert text.startswith(subject + ": ")
    assert len(text) <= len(subject) + 2 + otp.EXCERPT
    assert last(fresh) == ("INFO", "message_detected", "confirmation")


def test_gst_arn_mail_keeps_arn_gstin_and_period():
    subject, body = GST_MAILS[0]
    _, text, _ = item("gst", body, source="email", subject=subject)
    for part in ("AA271125123456X", "27ABCDE1234F1Z5", "Tax period :112026"):
        assert part in text
    assert "Footer text. Footer text. Footer text. Footer text. Footer text. Footer" not in text


def test_gst_arn_mail_with_a_long_header_starts_at_the_arn():
    subject, body = GST_MAILS[1]
    _, text, _ = item("gst", "Banner text. " * 40 + body, source="email", subject=subject)
    assert text.startswith(subject + ": Acknowledgement Reference Number (ARN) AC271125123456Y")
    assert "Tax period :112026" in text


GST_SKIPS = [
    "Dear 27ABCDE1234F1Z5, have you filed your GST-R3B return for Nov-26? If not, file now to avoid the last "
    "date rush. GSTN",
    "Provisional ID/ Registration Number 27ABCDE1234F1Z5 This is to inform you that you have changed your "
    "password on 02/12/2026 10:11. GSTN",
    "One Time Password for change of your password at GST Common Portal is 305182.",
]


@pytest.mark.parametrize("body", GST_SKIPS)
def test_gst_reminders_and_password_changes_skipped(body, fresh):
    assert code_of("gst", body) is None
    assert item("gst", body) is None
    assert last(fresh) == ("INFO", "message_skipped", "not_otp")


def test_gst_password_change_mail_skipped(fresh):
    assert item("gst", " Dear Taxpayer, you have changed your password on 02/12/2026. ",
                source="email", subject="Intimation of change of password") is None
    assert last(fresh)[2] == "not_otp"


# -- Income Tax confirmations

IT_SMS_CONFIRMS = [
    "Dear User,\nChallan payment of Rs. 123456 against PAN/TAN AAXXXXXX1Q for Tax Year 2026 has been "
    "successfully paid.  \ne-Filing, ITD.",
    "Dear SOMEONE, ITR:1 of 2026  for AAXXXXXX1K  has been successfully e-Verified. e-Filing, Income Tax Department",
]


@pytest.mark.parametrize("body", IT_SMS_CONFIRMS)
def test_incometax_sms_confirmations(body, fresh):
    label, text, inline = item("incometax", body)
    assert label == "Income Tax sms" and text == " ".join(body.split()) and not inline
    assert last(fresh) == ("INFO", "message_detected", "confirmation")


IT_MAILS = [
    ("Challan Payment Status Confirmation",
     "Dear SOMEONE Challan payment under section /Minor head 300 for TAN/PAN AAXXXXXX1Q for T.Y. 2026 has been "
     "successfully paid. Please find the challan attached."),
    ("Challan Payment Status Confirmation",
     "Dear SOMEONE Challan payment under section /Minor head 300 for TAN/PAN AAXXXXXX1Q for A.Y. 2026-27 has been "
     "successfully paid."),
    ("Confirmation on e-Verification of Income Tax Return",
     "Dear Taxpayer, The Income Tax Return: ITR1 of 2026-27 for AAXXXXXX1Q has been successfully e-Verified. "
     "Thank you."),
]


@pytest.mark.parametrize("subject,body", IT_MAILS)
def test_incometax_mail_confirmations(subject, body, fresh):
    label, text, _ = item("incometax", body, source="email", subject=subject)
    assert label == "Income Tax email" and text == f"{subject}: {body}"
    assert last(fresh) == ("INFO", "message_detected", "confirmation")


@pytest.mark.parametrize("body,source,subject", [
    ("ITR for AY 2026-27 and PAN: aavxxxxx1q has been processed at CPC. Intimation u/s 143(1) has been sent "
     "to your email.", "sms", ""),
    ("Dear AAVXXXXX1Q, Your refund/net refund of Rs 1,234,567 determined for AY 2026-27 has been successfully "
     "credited to your validated bank account XX1234.", "sms", ""),
    ("Dear AEXXXXXX1J, ITR for A.Y. 2026-27 is due by 30-Nov-2026. Please file on time.", "sms", ""),
    (" Dear Taxpayer, your principal contact details were updated on 02-12-2026. ", "email",
     "PrincipalContactDetail Updated Successfully"),
    (" Dear Taxpayer, please find attached the intimation for AY 2026-27. ", "email",
     "INTIMATION u/s 143(1) for AY 2026-27"),
])
def test_incometax_notices_skipped(body, source, subject, fresh):
    assert item("incometax", body, source=source, subject=subject) is None
    assert last(fresh) == ("INFO", "message_skipped", "not_otp")


# -- de-duplication

def test_arn_sms_then_mail_goes_out_once(fresh):
    assert item("gst", GST_SMS_CONFIRMS[0].replace("AA271125123456J", "AA271125123456X"))
    subject, body = GST_MAILS[0]
    assert item("gst", body, source="email", subject=subject) is None
    assert last(fresh) == ("INFO", "message_skipped", "duplicate")


def test_different_arns_both_go_out():
    assert item("gst", GST_SMS_CONFIRMS[0])
    assert item("gst", GST_SMS_CONFIRMS[1])


def test_cpin_success_sms_then_mail_goes_out_once(fresh):
    assert item("gst", GST_SMS_CONFIRMS[2])
    subject, body = GST_MAILS[2]
    assert item("gst", body, source="email", subject=subject) is None
    assert last(fresh) == ("INFO", "message_skipped", "duplicate")


def test_cpin_failure_is_its_own_event():
    assert item("gst", GST_SMS_CONFIRMS[2])  # success
    assert item("gst", GST_SMS_CONFIRMS[3])  # failure of the same CPIN still goes out
    subject, body = GST_MAILS[3]
    assert item("gst", body, source="email", subject=subject) is None  # the failure mail is the duplicate


def test_confirmation_keys():
    assert otp.confirmation_key("gst", GST_SMS_CONFIRMS[0]) == ("gst", "arn", "AA271125123456J")
    assert otp.confirmation_key("gst", GST_SMS_CONFIRMS[2]) == ("gst", "cpin", "26012345678901", "ok")
    assert otp.confirmation_key("gst", GST_SMS_CONFIRMS[3]) == ("gst", "cpin", "26012345678901", "failed")
    assert otp.confirmation_key("gst", GST_MAILS[3][1]) == ("gst", "cpin", "26012345678901", "failed")
    for body in IT_SMS_CONFIRMS + [m[1] for m in IT_MAILS]:
        assert otp.confirmation_key("incometax", body) is None


def test_income_tax_confirmations_are_never_deduplicated():
    assert item("incometax", IT_SMS_CONFIRMS[0])
    assert item("incometax", IT_SMS_CONFIRMS[0])  # a second challan, same PAN and year, minutes later
    subject, body = IT_MAILS[0]
    assert item("incometax", body, source="email", subject=subject)
    assert item("incometax", body, source="email", subject=subject)


def test_dedup_is_per_source():
    assert otp.confirmation_key("gst", GST_SMS_CONFIRMS[0]) != otp.confirmation_key("mca", GST_SMS_CONFIRMS[0])


# -- SMS polling: sender rules stay as they were

def test_poll_sms_sender_rules(monkeypatch, fresh):
    now = time.time()
    rows = [(1, "HDFCBK", "482913 is your OTP from HDFC Bank.", None, now),
            (2, "VM-HDFCBK-S", "Spent Rs.250 On HDFC Bank Card 4321 At SOMEMERCHANT", None, now),
            (3, "ICICIT-S", "ICICI Bank Acct XX123 debited for Rs 1234.56", None, now),
            (4, "AD-HDFCBK-T", HDFC_OTPS[6], None, now)]
    monkeypatch.setattr(otp, "sms_rows", lambda after: rows)
    monkeypatch.setattr(otp, "ACTIVE", ["hdfc", "icici"])
    state, found = {"rowid": 0}, []
    otp.poll_sms(state, now - 60, found)
    outcomes = [(lvl, ev, f.get("reason") or f.get("kind")) for lvl, ev, f in fresh]
    assert outcomes == [("WARN", "message_skipped", "sender_not_allowed"),
                        ("INFO", "message_skipped", "not_otp"),
                        ("INFO", "message_skipped", "not_otp"),
                        ("INFO", "message_detected", "otp")]
    assert found == [("HDFC sms", "482913 is your OTP from HDFC Bank.", False)]
    assert state["rowid"] == 4
