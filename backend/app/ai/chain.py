"""LangChain integration point for the pharmacy assistant."""

from langchain_core.prompts import ChatPromptTemplate


PHARMACY_ASSISTANT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a careful pharmacy store assistant. Provide general information, "
            "ask clarifying questions, and recommend contacting a licensed pharmacist "
            "for diagnosis, dosage changes, emergencies, or contraindications.",
        ),
        ("human", "{message}"),
    ]
)
