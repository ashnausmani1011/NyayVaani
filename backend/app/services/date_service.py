
import re


MONTHS = (
    "January|February|March|April|May|June|July|August|"
    "September|October|November|December"
)

DATE_PATTERNS = [
    rf"\b\d{{1,2}}\s+(?:{MONTHS})\s+\d{{4}}\b",
    rf"\b(?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}}\b",
    r"\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b",
]

HEARING_KEYWORDS = re.compile(
    r"\b(?:hearing|listed for hearing)\b",
    re.IGNORECASE
)


def extract_hearing_dates(pages: list):

    extracted_dates = []
    seen_dates = set()

    for page in pages:

        page_number = page["page_number"]
        page_text = page["text"]

        normalized_text = re.sub(r"\s+", " ", page_text)

        sentences = re.split(
            r"(?<=[.!?])\s+",
            normalized_text
        )

        for sentence in sentences:

            sentence = sentence.strip()

            if not sentence:
                continue

            if not HEARING_KEYWORDS.search(sentence):
                continue

            for pattern in DATE_PATTERNS:

                for match in re.finditer(
                    pattern,
                    sentence,
                    re.IGNORECASE
                ):

                    date_text = match.group(0)

                    unique_key = (page_number, date_text.lower())

                    if unique_key in seen_dates:
                        continue

                    seen_dates.add(unique_key)

                    extracted_dates.append({
                        "page_number": page_number,
                        "date_text": date_text,
                        "source_text": sentence,
                        "verification_status": "not_verified"
                    })

    return extracted_dates
