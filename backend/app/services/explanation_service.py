
import re


# Simple, conversational explanations of common legal terms.
LEGAL_PHRASES = {
    "plaintiff": {
        "hi": "वादी: वह व्यक्ति जिसने अदालत में मामला शुरू किया है।",
        "mr": "वादी: ज्या व्यक्तीने न्यायालयात दावा दाखल केला आहे."
    },
    "defendant": {
        "hi": "प्रतिवादी: वह व्यक्ति जिसके खिलाफ मामला दर्ज किया गया है।",
        "mr": "प्रतिवादी: ज्याच्याविरुद्ध न्यायालयात दावा दाखल केला आहे."
    },
    "petitioner": {
        "hi": "याचिकाकर्ता: वह व्यक्ति जिसने अदालत से कोई मांग की है।",
        "mr": "याचिकाकर्ता: ज्या व्यक्तीने न्यायालयाकडे काही मागणी केली आहे."
    },
    "respondent": {
        "hi": "उत्तरदाता: वह व्यक्ति जिसे याचिका का जवाब देना है।",
        "mr": "उत्तरदाता: ज्या व्यक्तीला याचिकेला उत्तर द्यायचे आहे."
    },
    "both parties": {
        "hi": "दोनों पक्ष: मामले से जुड़े दोनों लोग या समूह।",
        "mr": "दोन्ही पक्ष: प्रकरणाशी संबंधित दोन्ही बाजू."
    },
    "submit their required documents": {
        "hi": "उन्हें जरूरी कागजात अदालत में जमा करने हैं।",
        "mr": "त्यांना आवश्यक कागदपत्रे न्यायालयात जमा करायची आहेत."
    },
    "matter was presented before the court": {
        "hi": "मामला अदालत के सामने सुनवाई के लिए रखा गया।",
        "mr": "प्रकरण सुनावणीसाठी न्यायालयासमोर ठेवण्यात आले."
    },

    # Civil court terminology
    "affidavit": {
        "hi": "शपथपत्र: शपथ लेकर दिया गया लिखित बयान।",
        "mr": "प्रतिज्ञापत्र: शपथ घेऊन दिलेले लेखी निवेदन."
    },
    "civil suit": {
        "hi": "दीवानी मुकदमा: संपत्ति, पैसे या नागरिक अधिकारों से जुड़ा मामला।",
        "mr": "दिवाणी दावा: मालमत्ता, पैसे किंवा नागरी हक्कांशी संबंधित प्रकरण."
    },
    "application filed": {
        "hi": "आवेदन दाखिल हुआ: अदालत में कोई मांग रखने के लिए आवेदन जमा किया गया।",
        "mr": "अर्ज दाखल झाला: न्यायालयाकडे मागणी करण्यासाठी अर्ज जमा केला गेला."
    },
    "notice issued": {
        "hi": "नोटिस जारी हुई: अदालत ने संबंधित व्यक्ति को आधिकारिक सूचना भेजने को कहा।",
        "mr": "नोटीस जारी झाली: संबंधित व्यक्तीला अधिकृत सूचना पाठवण्यास न्यायालयाने सांगितले."
    },
    "suit dismissed": {
        "hi": "मुकदमा खारिज हुआ: अदालत ने इस मुकदमे को आगे स्वीकार नहीं किया।",
        "mr": "दावा फेटाळला: न्यायालयाने हा दावा स्वीकारला नाही."
    },

    # Criminal court terminology
    "accused": {
        "hi": "आरोपी: जिस व्यक्ति पर अपराध करने का आरोप लगा है। अभी उसे दोषी नहीं माना गया है।",
        "mr": "आरोपी: ज्या व्यक्तीवर गुन्ह्याचा आरोप आहे. अजून त्याला दोषी ठरवलेले नाही."
    },
    "complainant": {
        "hi": "शिकायतकर्ता: वह व्यक्ति जिसने पुलिस या संबंधित अधिकारी के पास शिकायत की है।",
        "mr": "तक्रारदार: ज्या व्यक्तीने पोलीस किंवा संबंधित अधिकाऱ्यांकडे तक्रार केली आहे."
    },
    "prosecution": {
        "hi": "अभियोजन पक्ष: वह पक्ष जो आरोपी के खिलाफ अदालत में मामला रखता है।",
        "mr": "अभियोजन पक्ष: जो पक्ष आरोपीविरुद्ध न्यायालयात बाजू मांडतो."
    },
    "defence": {
        "hi": "बचाव पक्ष: वह पक्ष जो आरोपी की तरफ से अदालत में बात रखता है।",
        "mr": "बचाव पक्ष: जो पक्ष आरोपीच्या वतीने न्यायालयात बाजू मांडतो."
    },
    "charges framed": {
        "hi": "आरोप तय हुए: अदालत ने तय किया कि आरोपी पर किन आरोपों की सुनवाई होगी।",
        "mr": "आरोप निश्चित झाले: आरोपीविरुद्ध कोणत्या आरोपांवर सुनावणी होईल हे न्यायालयाने ठरवले."
    },
    "witness": {
        "hi": "गवाह: वह व्यक्ति जो मामले के बारे में अदालत को जानकारी देता है।",
        "mr": "साक्षीदार: जी व्यक्ती प्रकरणाबद्दल न्यायालयाला माहिती देते."
    },
    "summons": {
        "hi": "समन: अदालत का आदेश जिसमें किसी व्यक्ति को पेश होने के लिए कहा जाता है।",
        "mr": "समन्स: न्यायालयाचा आदेश, ज्यात एखाद्या व्यक्तीला हजर राहण्यास सांगितले जाते."
    },
    "warrant": {
        "hi": "वारंट: अदालत का कानूनी आदेश, जैसे किसी को गिरफ्तार करने या तलाशी लेने का आदेश।",
        "mr": "वॉरंट: अटक किंवा झडती घेण्यासारख्या कारवाईसाठी न्यायालयाचा कायदेशीर आदेश."
    },

    # Hearing and proceedings
    "evidence": {
        "hi": "सबूत: मामले से जुड़ी वह जानकारी या चीज जो अदालत में पेश की जाती है।",
        "mr": "पुरावा: प्रकरणाशी संबंधित माहिती किंवा वस्तू जी न्यायालयात सादर केली जाते."
    },
    "next hearing": {
        "hi": "अगली सुनवाई: वह अगली तारीख जब अदालत मामले को सुनेगी।",
        "mr": "पुढील सुनावणी: ज्या पुढील तारखेला न्यायालय प्रकरण ऐकेल."
    },
    "matter adjourned": {
        "hi": "सुनवाई टल गई: अदालत ने मामले की सुनवाई किसी दूसरी तारीख पर रख दी।",
        "mr": "सुनावणी पुढे ढकलली: न्यायालयाने प्रकरणाची सुनावणी दुसऱ्या तारखेला ठेवली."
    },
    "matter was adjourned": {
        "hi": "सुनवाई दूसरी तारीख पर रख दी गई।",
        "mr": "सुनावणी दुसऱ्या तारखेला ठेवली."
    }
}


# Outcome rules. Each category is checked independently.
OUTCOME_RULES = [
    {
        "key": "bail not granted",
        "category": "bail",
        "polarity": "negative",
        "pattern": (
            r"\b(?:"
            r"bail\s+(?:(?:was|is|has been|had been)\s+)?not\s+granted"
            r"|(?:(?:was|is|are|were|has|have|had)\s+)?"
            r"not\s+(?:been\s+)?granted\s+bail"
            r")\b"
        ),
        "hi": "जमानत नहीं मिली: अदालत ने आरोपी को जमानत देने की अनुमति नहीं दी।",
        "mr": "जामीन मिळाला नाही: न्यायालयाने आरोपीला जामीन देण्याची परवानगी दिली नाही."
    },
    {
        "key": "bail rejected",
        "category": "bail",
        "polarity": "positive",
        "pattern": r"\bbail\s+(?:(?:was|is|has been|had been)\s+)?rejected\b",
        "hi": "जमानत खारिज हुई: अदालत ने जमानत देने की मांग स्वीकार नहीं की।",
        "mr": "जामीन नाकारला: न्यायालयाने जामीन देण्याची मागणी मान्य केली नाही."
    },
    {
        "key": "bail granted",
        "category": "bail",
        "polarity": "positive",
        "pattern": r"\b(?:bail\s+(?:(?:was|is|has been|had been)\s+)?granted|granted\s+bail)\b",
        "hi": "जमानत मिल गई: अदालत ने आरोपी को कुछ शर्तों पर जेल से बाहर रहने की अनुमति दी।",
        "mr": "जामीन मंजूर झाला: न्यायालयाने आरोपीला काही अटींवर तुरुंगाबाहेर राहण्याची परवानगी दिली."
    },
    {
        "key": "application not allowed",
        "category": "application",
        "polarity": "negative",
        "pattern": r"\bapplication\s+(?:(?:was|is|has been|had been)\s+)?not\s+allowed\b",
        "hi": "आवेदन मंजूर नहीं हुआ: अदालत ने आवेदन में की गई मांग स्वीकार नहीं की।",
        "mr": "अर्ज मंजूर झाला नाही: न्यायालयाने अर्जातील मागणी मान्य केली नाही."
    },
    {
        "key": "application rejected",
        "category": "application",
        "polarity": "positive",
        "pattern": r"\bapplication\s+(?:(?:was|is|has been|had been)\s+)?rejected\b",
        "hi": "आवेदन खारिज हुआ: अदालत ने आवेदन स्वीकार नहीं किया।",
        "mr": "अर्ज फेटाळला: न्यायालयाने अर्ज स्वीकारला नाही."
    },
    {
        "key": "application allowed",
        "category": "application",
        "polarity": "positive",
        "pattern": r"\bapplication\s+(?:(?:was|is|has been|had been)\s+)?allowed\b",
        "hi": "आवेदन मंजूर हुआ: अदालत ने आवेदन में की गई मांग स्वीकार कर ली।",
        "mr": "अर्ज मंजूर झाला: न्यायालयाने अर्जातील मागणी मान्य केली."
    }
]


def normalize_pdf_text(page_text: str) -> str:
    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in page_text.splitlines()
        if line.strip()
    ]

    merged_lines = []

    for line in lines:

        if (
            merged_lines
            and line[0].islower()
            and not re.search(r"[.!?]$", merged_lines[-1])
        ):
            merged_lines[-1] += " " + line

        else:
            merged_lines.append(line)

    return "\n".join(merged_lines)


def explain_order(pages: list, language: str):

    if language not in ("hi", "mr"):
        raise ValueError("Language must be 'hi' or 'mr'.")

    explanations = []

    for page in pages:

        page_number = page["page_number"]
        page_text = page["text"]

        # Preserve headings and join wrapped sentence lines.
        # normalized_text = normalize_pdf_text(page_text)
        #  Split at sentence endings and preserved line boundaries.
    normalized_text = normalize_pdf_text(page_text)
    sentences = re.split(
         r"(?<=[.!?])\s+|\n+",
         normalized_text
         )

    for sentence in sentences:

            sentence = sentence.strip()

            if not sentence:
                continue

            normalized_sentence = sentence.casefold()

            matched_phrases = []
            simple_explanations = []

            # Match general legal terminology.
            for phrase, translations in LEGAL_PHRASES.items():

                pattern = r"\b" + re.escape(phrase) + r"\b"

                if re.search(pattern, normalized_sentence):

                    matched_phrases.append(phrase)
                    simple_explanations.append(translations[language])

            # Match outcome phrases independently by category.
            for category in ("bail", "application"):

                category_rules = [
                    rule for rule in OUTCOME_RULES
                    if rule["category"] == category
                ]

                negative_rule = next(
                    (
                        rule for rule in category_rules
                        if rule["polarity"] == "negative"
                        and re.search(rule["pattern"], normalized_sentence)
                    ),
                    None
                )

                if negative_rule:

                    matched_phrases.append(negative_rule["key"])
                    simple_explanations.append(negative_rule[language])
                    continue

                # Do not interpret "not rejected" as "rejected".
                if re.search(
                    r"\b(?:not|never)\s+(?:been\s+)?rejected\b",
                    normalized_sentence
                ):
                    continue

                for rule in category_rules:

                    if rule["polarity"] != "positive":
                        continue

                    if re.search(rule["pattern"], normalized_sentence):

                        matched_phrases.append(rule["key"])
                        simple_explanations.append(rule[language])

            if matched_phrases:

                explanations.append({
                    "page_number": page_number,
                    "original_text": sentence,
                    "matched_phrases": matched_phrases,
                    "explanations": simple_explanations
                })

    return {
        "success": True,
        "language": language,
        "total_explanations": len(explanations),
        "explanations": explanations,
        "message": (
            "Supported legal phrases were explained."
            if explanations
            else "No supported legal phrases were found in this document."
        )
    }
