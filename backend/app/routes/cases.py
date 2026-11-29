from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/cases", tags=["Cases"])

# Fictional records for demonstration only.
DEMO_CASES = [
    {
        "case_id": "DEMO001",
        "case_number": "DEMO-2026-001",
        "court": "Demo District Court, Mumbai",
        "case_type": "Civil",
        "petitioner": "Demo Applicant A",
        "respondent": "Demo Respondent A",
        "status": "Pending",
        "next_hearing": "2026-12-15",
        "latest_order": "The matter is listed for the next hearing.",
        "explanation_hi": "इस मामले की अगली सुनवाई 15 दिसंबर 2026 को रखी गई है।",
        "explanation_mr": "या प्रकरणाची पुढील सुनावणी 15 डिसेंबर 2026 रोजी ठेवण्यात आली आहे.",
        "order_explanation_hi": "अदालत ने इस मामले को अगली सुनवाई के लिए सूचीबद्ध किया है।",
        "order_explanation_mr": "न्यायालयाने हे प्रकरण पुढील सुनावणीसाठी सूचीबद्ध केले आहे."
    },
    {
        "case_id": "DEMO002",
        "case_number": "DEMO-2026-002",
        "court": "Demo District Court, Pune",
        "case_type": "Criminal",
        "petitioner": "Demo Applicant B",
        "respondent": "Demo Respondent B",
        "status": "Pending",
        "next_hearing": "2026-12-20",
        "latest_order": "The court has directed the parties to submit documents.",
        "explanation_hi": "अदालत ने दोनों पक्षों को ज़रूरी दस्तावेज़ जमा करने को कहा है।",
        "explanation_mr": "न्यायालयाने दोन्ही पक्षांना आवश्यक कागदपत्रे जमा करण्यास सांगितले आहे.",
        "order_explanation_hi": "अदालत ने दोनों पक्षों को ज़रूरी दस्तावेज़ जमा करने का निर्देश दिया है।",
        "order_explanation_mr": "न्यायालयाने दोन्ही पक्षांना आवश्यक कागदपत्रे जमा करण्याचे निर्देश दिले आहेत."
    }
]


class CaseSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)


class CaseConfirmRequest(BaseModel):
    case_id: str
    confirmed: bool
    language: Literal["hi", "mr"] = "hi"


def normalize_search_text(value: str) -> str:
    value = value.strip().lower().replace("डेमो", "demo")
    hindi_digits = str.maketrans("०१२३४५६७८९", "0123456789")
    value = value.translate(hindi_digits)
    return "".join(character for character in value if character.isalnum())


@router.post("/search")
def search_cases(payload: CaseSearchRequest):
    query = normalize_search_text(payload.query)

    if query in {"demo", "democase"}:
        matches = []
    else:
        exact_matches = [
            case for case in DEMO_CASES
            if query == normalize_search_text(case["case_number"])
        ]

        matches = exact_matches or [
            case for case in DEMO_CASES
            if query in normalize_search_text(case["case_number"])
            or query in normalize_search_text(case["petitioner"])
            or query in normalize_search_text(case["respondent"])
        ]

    return {
        "success": True,
        "demo_mode": True,
        "message": "These are fictional demonstration records, not real court records.",
        "total_matches": len(matches),
        "matches": [
            {
                "case_id": case["case_id"],
                "case_number": case["case_number"],
                "court": case["court"],
                "case_type": case["case_type"],
                "petitioner": case["petitioner"],
                "respondent": case["respondent"]
            }
            for case in matches
        ]
    }


@router.post("/confirm")
def confirm_case(payload: CaseConfirmRequest):
    case = next(
        (item for item in DEMO_CASES if item["case_id"] == payload.case_id),
        None
    )

    if not case:
        return {
            "success": False,
            "message": "Case not found."
        }

    if not payload.confirmed:
        return {
            "success": True,
            "confirmed": False,
            "message": "Case confirmation declined. Please search again."
        }

    return {
        "success": True,
        "demo_mode": True,
        "confirmed": True,
        "message": "Fictional demo case details.",
        "case": {
            "case_number": case["case_number"],
            "court": case["court"],
            "case_type": case["case_type"],
            "status": case["status"],
            "next_hearing": case["next_hearing"],
            "latest_order": case["latest_order"],
            "simple_explanation": (
                case["explanation_mr"]
                if payload.language == "mr"
                else case["explanation_hi"]
            ),
            "order_explanation": (
                case["order_explanation_mr"]
                if payload.language == "mr"
                else case["order_explanation_hi"]
            )
        }
    }
