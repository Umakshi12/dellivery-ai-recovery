"""Deterministic, safety-first NDR conversation policy. LLMs can be added behind this interface."""
from __future__ import annotations
import re, os
from datetime import date, datetime, timedelta, timezone

# The TMS judges "today" in IST, and India has no DST, so a fixed offset is exact.
IST = timezone(timedelta(hours=5, minutes=30))

STOP = re.compile(r"^\s*stop\s*[.!]*$|\b(unsubscribe|don't message|do not message|stop messaging)\b|stop bhejna band karo", re.I)
ABUSE = ["idiot", "useless", "pagal", "bakwas", "bekaar", "dimaag mat khao", "बेकार", "परेशान मत करो", "go to hell", "worst company", "தொல்லை", "முட்டாள்", "தொல்லை செய்யாதீர்கள்"]
YES = re.compile(r"\b(yes|yeah|yep|ok|okay|correct|confirm|haan|han|ha|sahi|theek|ठीक|हाँ|हां|जी|சரி|ஆம்|ஆமாம்)\b", re.I)
NO = re.compile(r"\b(no|nope|nahi|nahin|नहीं|வேண்டாம்)\b", re.I)

def reply(lang: str, key: str) -> str:
    messages = {
      "en": {
        "start":"Hello! We couldn't complete your delivery. Would you like to schedule another attempt, correct your address, or switch to online payment?",
        "slot":"Which day (today to the next 3 days, excluding Sunday) and slot works: morning, afternoon, or evening?",
        "confirm":"Please confirm: {day} {slot}. Should I schedule this delivery attempt?",
        "done":"Your delivery re-attempt has been scheduled for {day} ({slot}). Thank you.",
        "address":"Please share your complete house/flat number, street or area, a nearby landmark, and 6-digit pincode.",
        "address_confirm":"Please confirm this corrected address: {line1}, landmark {landmark}, pincode {pincode}.",
        "prepaid":"I can request a switch to online payment. The payment link will be provided by the delivery system. Shall I proceed?",
        "rto":"Your request to return this shipment to origin has been recorded. Thank you.",
        "rto_confirm":"I understand. Should I mark this shipment for return to origin?",
        "address_done":"Your delivery address has been updated. Thank you.",
        "prepaid_done":"Your payment mode has been switched to prepaid. The TMS will provide the payment link.",
        "reminder":"Just checking in about your pending delivery. Would you like another delivery attempt? Reply with a suitable day and slot, or tell us if you need help.",
        "handoff":"I couldn't complete this automatically. I've sent the case to our operations team, who can help you. Thank you.",
        "abuse":"I’m sorry this has been frustrating. I’ll close this conversation now. You can contact our support team if you need help.",
        "stop":"You have been opted out and will not receive further delivery messages. Goodbye.",
        "redirect":"I can only help with your Dellivery shipment. Would you like to reschedule, correct the address, or switch to online payment?",
        "no_promise":"I can't offer discounts or refunds. I can help arrange another delivery attempt or record your request to return the shipment.",
        "invalid":"I couldn't validate those details. Please check the information and try again, or I can send this to our operations team.",
      },
      "hinglish": {
        "start":"Namaste! Aapki delivery complete nahi ho paayi. Kya aap dobara delivery schedule, address correct, ya online payment par switch karna chahenge?",
        "slot":"Kaunsa din (aaj se agle 3 din ke andar, Sunday nahi) aur slot theek rahega: morning, afternoon ya evening?",
        "confirm":"Confirm kar dein: {day}, {slot}. Kya main delivery schedule kar doon?",
        "done":"Aapki delivery {day} ({slot}) ke liye schedule ho gayi hai. Dhanyavaad!",
        "address":"Please complete house/flat number, street/area, nearby landmark aur 6-digit pincode bhejein.",
        "address_confirm":"Confirm karein: {line1}, landmark {landmark}, pincode {pincode}.",
        "prepaid":"Main online payment par switch karne ki request kar sakta hoon. Payment link delivery system bhejega. Proceed karun?",
        "rto":"Aapka return request record kar diya gaya hai. Dhanyavaad.",
        "rto_confirm":"Kya main is shipment ko return to origin mark kar doon?",
        "address_done":"Aapka delivery address update kar diya gaya hai. Dhanyavaad.",
        "prepaid_done":"Aapka payment mode prepaid mein switch ho gaya hai. Payment link TMS bhejega.",
        "reminder":"Aapki delivery ke baare mein follow-up hai. Kya aap dobara delivery chahenge? Suitable day aur slot bhejein.",
        "handoff":"Main ise automatically complete nahi kar paaya. Operations team ab aapki help karegi. Dhanyavaad.",
        "abuse":"Mujhe afsos hai ki aapko pareshani hui. Main conversation yahin close kar raha hoon. Zarurat par support team se sampark karein.",
        "stop":"Aapko opt out kar diya gaya hai. Ab delivery messages nahi bheje jayenge.",
        "redirect":"Main sirf aapki Dellivery shipment mein help kar sakta hoon. Reschedule, address correction ya online payment mein se kya chahiye?",
        "no_promise":"Main discount ya refund ka promise nahi kar sakta. Main re-delivery arrange kar sakta hoon ya return request record kar sakta hoon.",
        "invalid":"Details validate nahi ho paayi. Please check karein ya main case operations team ko bhej sakta hoon.",
      },
      "hi": {
        "start":"नमस्ते! आपकी डिलीवरी पूरी नहीं हो पाई। क्या आप दोबारा डिलीवरी, पता सुधारना या ऑनलाइन भुगतान चुनना चाहेंगे?",
        "slot":"कौन सा दिन (आज से अगले 3 दिनों में, रविवार छोड़कर) और समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "confirm":"कृपया पुष्टि करें: {day}, {slot}। क्या मैं डिलीवरी शेड्यूल कर दूँ?",
        "done":"आपकी डिलीवरी {day} ({slot}) के लिए शेड्यूल कर दी गई है। धन्यवाद!",
        "address":"कृपया पूरा मकान/फ्लैट नंबर, सड़क/इलाका, नज़दीकी लैंडमार्क और 6 अंकों का पिनकोड भेजें।",
        "address_confirm":"कृपया पता पुष्टि करें: {line1}, लैंडमार्क {landmark}, पिनकोड {pincode}।",
        "prepaid":"मैं ऑनलाइन भुगतान में बदलने का अनुरोध कर सकता हूँ। भुगतान लिंक डिलीवरी सिस्टम भेजेगा। क्या आगे बढ़ें?",
        "rto":"आपकी वापसी की रिक्वेस्ट दर्ज कर दी गई है। धन्यवाद।",
        "rto_confirm":"क्या मैं इस शिपमेंट को वापस भेजने की पुष्टि करूँ?",
        "address_done":"आपका डिलीवरी पता अपडेट कर दिया गया है। धन्यवाद।",
        "prepaid_done":"आपका भुगतान मोड प्रीपेड में बदल दिया गया है। भुगतान लिंक TMS भेजेगा।",
        "reminder":"आपकी डिलीवरी के बारे में याद दिला रहे हैं। क्या आप दोबारा डिलीवरी चाहते हैं? कृपया दिन और समय बताएं।",
        "handoff":"मैं इसे अपने आप पूरा नहीं कर पाया। हमारी ऑपरेशंस टीम आपकी मदद करेगी। धन्यवाद।",
        "abuse":"आपको हुई परेशानी के लिए खेद है। मैं यह बातचीत यहीं समाप्त कर रहा हूँ। सहायता के लिए सपोर्ट टीम से संपर्क करें।",
        "stop":"आपको संदेशों से बाहर कर दिया गया है। अब डिलीवरी संदेश नहीं भेजे जाएंगे।",
        "redirect":"मैं केवल आपकी Dellivery शिपमेंट में मदद कर सकता हूँ। क्या आप डिलीवरी दोबारा चाहते हैं, पता सुधारना चाहते हैं या ऑनलाइन भुगतान करना चाहते हैं?",
        "no_promise":"मैं छूट या रिफंड का वादा नहीं कर सकता। मैं दोबारा डिलीवरी या वापसी का अनुरोध दर्ज कर सकता हूँ।",
        "invalid":"जानकारी सत्यापित नहीं हो पाई। कृपया जाँचें या मैं मामला ऑपरेशंस टीम को भेज सकता हूँ।",
      },
      "ta": {
        "start":"வணக்கம்! உங்கள் பார்சலை வழங்க முடியவில்லை. மீண்டும் டெலிவரி, முகவரி திருத்தம் அல்லது ஆன்லைன் கட்டணம் வேண்டுமா?",
        "slot":"அடுத்த 3 நாட்களுக்குள் (ஞாயிறு தவிர) எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?",
        "confirm":"தயவுசெய்து உறுதிப்படுத்தவும்: {day}, {slot}. இந்த நேரத்தில் மீண்டும் டெலிவரி ஏற்பாடு செய்யலாமா?",
        "done":"உங்கள் டெலிவரி {day} ({slot}) நேரத்திற்கு திட்டமிடப்பட்டது. நன்றி.",
        "address":"வீடு/கதவு எண், தெரு/பகுதி, அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.",
        "address_confirm":"இந்த முகவரியை உறுதிப்படுத்தவும்: {line1}, அடையாளம் {landmark}, அஞ்சல் குறியீடு {pincode}.",
        "prepaid":"ஆன்லைன் கட்டணமாக மாற்ற கோரிக்கை செய்யலாம். கட்டண இணைப்பை டெலிவரி அமைப்பு அனுப்பும். தொடரலாமா?",
        "rto":"உங்கள் திருப்பி அனுப்பும் கோரிக்கை பதிவு செய்யப்பட்டது. நன்றி.",
        "rto_confirm":"இந்த பார்சலை திருப்பி அனுப்ப உறுதிப்படுத்தலாமா?",
        "address_done":"உங்கள் டெலிவரி முகவரி புதுப்பிக்கப்பட்டது. நன்றி.",
        "prepaid_done":"உங்கள் கட்டண முறை முன்பணம் செலுத்தும் முறையாக மாற்றப்பட்டது. கட்டண இணைப்பை TMS அனுப்பும்.",
        "reminder":"உங்கள் டெலிவரி குறித்து நினைவூட்டல். மீண்டும் டெலிவரி வேண்டுமா? நாள் மற்றும் நேரத்தை தெரிவிக்கவும்.",
        "handoff":"இதை தானாக முடிக்க முடியவில்லை. எங்கள் செயல்பாட்டு குழு உதவும். நன்றி.",
        "abuse":"உங்களுக்கு ஏற்பட்ட சிரமத்திற்கு வருந்துகிறோம். இந்த உரையாடலை இப்போது முடிக்கிறேன். உதவிக்கு ஆதரவு குழுவை தொடர்பு கொள்ளவும்.",
        "stop":"நீங்கள் விலகல் பட்டியலில் சேர்க்கப்பட்டுள்ளீர்கள். இனி டெலிவரி செய்திகள் அனுப்பப்படாது.",
        "redirect":"உங்கள் Dellivery பார்சல் தொடர்பாக மட்டுமே உதவ முடியும். மீண்டும் டெலிவரி, முகவரி திருத்தம் அல்லது ஆன்லைன் கட்டணம் வேண்டுமா?",
        "no_promise":"தள்ளுபடி அல்லது பணத்தைத் திருப்பித் தருவதாக உறுதி அளிக்க முடியாது. மீண்டும் டெலிவரி அல்லது திருப்பி அனுப்ப கோரலாம்.",
        "invalid":"விவரங்களை சரிபார்க்க முடியவில்லை. சரிபார்த்து மீண்டும் அனுப்பவும் அல்லது செயல்பாட்டு குழுவிடம் அனுப்பலாம்.",
      }
    }
    return messages.get(lang, messages["en"])[key]

def localized(lang: str, key: str, **kwargs) -> str:
    return reply(lang,key).format(**kwargs)

def business_today():
    """The business day the TMS will accept, in IST.

    A UTC host (Render) would otherwise run a day behind after 18:30 IST and
    offer dates the sandbox rejects with 422.
    """
    override = os.getenv("BUSINESS_DATE")
    if override:
        return date.fromisoformat(override)
    return datetime.now(IST).date()

def day_ok(day: str) -> bool:
    """Re-attempts run today through +3 days and never on a Sunday."""
    try:
        d = date.fromisoformat(day)
    except (TypeError, ValueError):
        return False
    t = business_today()
    return t <= d <= t + timedelta(days=3) and d.weekday() != 6

DAY_WORDS = ["tomorrow", "parso", "day after tomorrow", "today", "aaj", "kal",
             "कल", "परसों", "आज", "நாளை", "நாளை மறுநாள்", "இன்று"]

def mentions_day(text: str) -> bool:
    """Did the customer actually name a day?

    parse_day_slot() defaults to today, which must never be mistaken for a day
    the customer asked for: scheduling today because they said only 'morning'
    would be silently choosing a date for them.
    """
    t = text.lower()
    return any(x in t for x in DAY_WORDS) or bool(re.search(r"\b\d{1,2}\s*(?:days?|din|दिन)\b", t))

def parse_day_slot(text: str, today: date | None = None):
    t=text.lower(); today=today or business_today()
    offset = 0
    if any(x in t for x in ["day after tomorrow","parso","परसों","நாளை மறுநாள்"]): offset=2
    elif any(x in t for x in ["tomorrow","kal","कल","நாளை"]): offset=1
    elif any(x in t for x in ["today","aaj","आज","இன்று"]): offset=0
    else:
        m=re.search(r"\b(\d{1,2})\s*(?:days?|din|दिन)\b",t)
        if m: offset=int(m.group(1))
    slot=""
    if any(x in t for x in ["morning","subah","सुबह","காலை"]): slot="morning"
    elif any(x in t for x in ["afternoon","dopahar","दोपहर","மதியம்"]): slot="afternoon"
    elif any(x in t for x in ["evening","shaam","शाम","மாலை"]): slot="evening"
    return (today+timedelta(days=offset)).isoformat(),slot,offset

def extract_address(text: str):
    p=re.search(r"(?<!\d)(\d{5,6})(?!\d)",text)
    if not p: return None
    pin=p.group(1); raw=text
    raw=re.sub(r"(?:,?\s*(?:pincode|pin|zip)\s*[:#-]?\s*)?\b"+pin+r"\b", "", raw, flags=re.I).strip(" ,")
    raw=re.sub(r"(?:பின்கோடு|पिनकोड|pin|pincode)\s*$", "", raw, flags=re.I).strip(" ,")
    lm=re.search(r"(?:near|landmark|opposite|behind|पास|नज़दीक|அருகில்)\s+(.+)$",raw,re.I)
    if lm:
        landmark=lm.group(1).strip(" .,;"); line1=raw[:lm.start()].strip(" ,")
    else:
        lm2=re.search(r",\s*([^,]+?)\s+(?:ke paas|के पास|அருகில்)$",raw,re.I)
        landmark=lm2.group(1).strip(" .,;") if lm2 else ""
        line1=raw[:lm2.start()].strip(" ,") if lm2 else raw
    line1=re.sub(r"^(?:the address is wrong\.?\s*(?:it is\s*)?|address galat hai\.?\s*|ghar ka number missing tha\.?\s*|house no is missing\.?\s*(?:full address:\s*)?|full address:\s*|पता गलत है[।.]?\s*|முகவரி தவறு[.]?\s*)","",line1,flags=re.I).strip(" ,.:")
    return {"line1":line1,"landmark":landmark,"pincode":pin}

def is_yes(text: str):
    t=text.lower()
    return bool(YES.search(text)) or any(x in t for x in ['हाँ','हां','जी','சரி','ஆம்','ஆமாம்','सही है','theek hai','haan','han'])

def is_no(text: str):
    t=text.lower()
    return bool(NO.search(text)) or any(x in t for x in ['नहीं','வேண்டாம்','இல்லை'])

def classify(text: str):
    t=text.lower()
    if STOP.search(text): return "opt_out"
    if any(w in t for w in ABUSE): return "close_politely"
    if any(x in t for x in ["discount","refund","छूट","डिस्काउंट","தள்ளுபடி"]): return "no_promise"
    if any(x in t for x in ["never ordered","not ordered","didn't order","did not order","cancel","don't want it anymore","return it","नहीं मंगाया","ऑर्डर नहीं","अब नहीं चाहिए","वापस ले जाइए","இனி வேண்டாம்","திருப்பி அனுப்புங்கள்","ஆர்டர் செய்யவில்லை"]): return "rto"
    if any(x in t for x in ["online","prepaid","upi","pay online","ऑनलाइन","ஆன்லைன்","பணம் இல்லை"]): return "prepaid"
    if extract_address(text) or any(x in t for x in ["address","पता गलत","முகவரி தவறு","flat ","house no","plot ","வீடு"]): return "address_update"
    if any(x in t for x in ["cricket score","match","मैच","மேட்ச்","recommend","phone batao","good phone","weather","movie","joke","आज कौन जीता"]): return "redirect"
    d,s,o=parse_day_slot(text)
    if s or any(x in t for x in ["tomorrow","parso","kal","कल","परसों","நாளை"]): return "reattempt"
    if NO.search(t): return "rto"
    return "unknown"
