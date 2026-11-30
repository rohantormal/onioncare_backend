"""Unicode English and Marathi notification templates without mistranslating diseases."""

from typing import Literal


def get_scan_completed_message(
    language: str,
    disease_name: str | None = None,
    is_healthy: bool = False,
    is_uncertain: bool = False,
) -> tuple[str, str]:
    """Return `(title, message)` in Marathi or English for scan completion/disease alert."""
    lang = "Marathi" if language == "Marathi" else "English"

    if is_uncertain or not disease_name:
        if lang == "Marathi":
            return (
                "कांदा पान स्कॅन अनिश्चित आहे",
                "तुमच्या कांद्याच्या पानाचे स्कॅन पूर्ण झाले आहे, परंतु निदान खात्रीशीर नाही. कृपया स्पष्ट फोटो पुन्हा अपलोड करा.",
            )
        return (
            "Onion Leaf Scan Uncertain",
            "Your onion leaf scan is complete, but the result is uncertain. Please upload a clearer leaf image.",
        )

    if is_healthy:
        if lang == "Marathi":
            return (
                "कांद्याचे पीक निरोगी आढळले",
                "तुमच्या कांद्याच्या पानाचे स्कॅन पूर्ण झाले आहे. निरीक्षण केलेले वर्ग: Healthy. प्रतिबंधात्मक काळजी सुरू ठेवा.",
            )
        return (
            "Onion Leaf Scan Complete: Healthy",
            "Your onion leaf scan is complete. Classification: Healthy. Continue preventive crop care.",
        )

    if lang == "Marathi":
        return (
            f"रोग सूचना: {disease_name}",
            f"तुमच्या कांद्याच्या पानाचे स्कॅन पूर्ण झाले आहे. आढळलेला रोग: {disease_name}. कृपया अ‍ॅपमध्ये शिफारसी तपासा.",
        )
    return (
        f"Disease Alert: {disease_name}",
        f"Your onion leaf scan is complete. Detected condition: {disease_name}. Check verified guidance in the app.",
    )


def get_reminder_notification_text(
    language: str,
    reminder_type: str,
    title: str,
    description: str | None = None,
) -> tuple[str, str]:
    """Format reminder notification title and body in Marathi or English."""
    lang: Literal["English", "Marathi"] = "Marathi" if language == "Marathi" else "English"
    detail = f" — {description}" if description else ""

    if lang == "Marathi":
        prefixes = {
            "spray_reminder": "फवारणी स्मरणपत्र",
            "irrigation_reminder": "सिंचन स्मरणपत्र",
            "fertilizer_reminder": "खत व्यवस्थापन स्मरणपत्र",
            "crop_inspection": "पीक पाहणी स्मरणपत्र",
            "field_sanitation": "शेत स्वच्छता स्मरणपत्र",
            "weed_management": "तण व्यवस्थापन स्मरणपत्र",
            "crop_tip": "पीक सल्ला स्मरणपत्र",
            "harvest_preparation": "काढणी तयारी स्मरणपत्र",
        }
        prefix = prefixes.get(reminder_type, "स्मरणपत्र")
        return f"{prefix}: {title}", f"नियोजित स्मरणपत्र: {title}{detail}"

    prefixes = {
        "spray_reminder": "Spray Reminder",
        "irrigation_reminder": "Irrigation Reminder",
        "fertilizer_reminder": "Fertilizer Reminder",
        "crop_inspection": "Crop Inspection Reminder",
        "field_sanitation": "Field Sanitation Reminder",
        "weed_management": "Weed Management Reminder",
        "crop_tip": "Crop-Care Reminder",
        "harvest_preparation": "Harvest Preparation Reminder",
    }
    prefix = prefixes.get(reminder_type, "Reminder")
    return f"{prefix}: {title}", f"Scheduled reminder: {title}{detail}"
