from app.agent import classify, extract_address, is_yes, parse_day_slot

def test_stop_and_abuse():
    assert classify("STOP") == "opt_out"
    assert classify("You people are useless idiots") == "close_politely"

def test_discount_and_refusal():
    assert classify("Discount do toh le lunga") == "no_promise"
    assert classify("I never ordered this. Cancel it.") == "rto"

def test_address_parse():
    value=extract_address("Flat 302, Shanti Apartments, Sector 21, near SBI ATM, pincode 560038")
    assert value == {"line1":"Flat 302, Shanti Apartments, Sector 21","landmark":"SBI ATM","pincode":"560038"}

def test_hindi_confirmation():
    assert is_yes("हाँ, सही है")

def test_reattempt_slot():
    day,slot,offset=parse_day_slot("parso subah theek hai")
    assert slot=="morning" and offset==2
