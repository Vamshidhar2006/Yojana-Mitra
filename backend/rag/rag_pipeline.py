"""Generate grounded government-scheme answers using Gemini."""

import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from api.gemini_llm import client
from backend.rag.personalized_retrieval import personalized_search
from google.genai import types


MODEL_NAME = "gemini-3.5-flash-lite"
MAX_OUTPUT_TOKENS = 650

SUPPORTED_LANGUAGES = {
    "English",
    "Hindi",
    "Telugu",
    "Tamil",
    "Kannada",
    "Malayalam",
    "Marathi",
    "Gujarati",
    "Bengali",
    "Odia",
}


def _fallback_message(language):
    """Return a no-results message in the selected language."""

    messages = {
        "English": (
            "I couldn't find relevant government scheme information "
            "for your question in the available dataset. Please try a "
            "more specific question or consult the relevant official "
            "government portal."
        ),
        "Hindi": (
            "उपलब्ध डेटा में आपके प्रश्न से संबंधित सरकारी योजनाओं की "
            "जानकारी नहीं मिली। कृपया अधिक स्पष्ट प्रश्न पूछें या संबंधित "
            "आधिकारिक सरकारी वेबसाइट देखें।"
        ),
        "Telugu": (
            "మీ ప్రశ్నకు సంబంధించిన ప్రభుత్వ పథకాల సమాచారం అందుబాటులో ఉన్న "
            "డేటాలో కనుగొనలేకపోయాను. దయచేసి మరింత స్పష్టమైన ప్రశ్న అడగండి "
            "లేదా సంబంధిత అధికారిక ప్రభుత్వ వెబ్‌సైట్‌ను పరిశీలించండి."
        ),
        "Tamil": (
            "உங்கள் கேள்விக்குத் தொடர்புடைய அரசு திட்டத் தகவல்கள் கிடைக்கவில்லை. "
            "தயவுசெய்து இன்னும் தெளிவான கேள்வியைக் கேளுங்கள் அல்லது சம்பந்தப்பட்ட "
            "அதிகாரப்பூர்வ அரசு இணையதளத்தைப் பாருங்கள்."
        ),
        "Kannada": (
            "ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಸಂಬಂಧಿಸಿದ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಮಾಹಿತಿ ಲಭ್ಯವಿರುವ "
            "ದತ್ತಾಂಶದಲ್ಲಿ ಕಂಡುಬಂದಿಲ್ಲ. ದಯವಿಟ್ಟು ಹೆಚ್ಚು ಸ್ಪಷ್ಟವಾದ ಪ್ರಶ್ನೆಯನ್ನು "
            "ಕೇಳಿ ಅಥವಾ ಸಂಬಂಧಿತ ಅಧಿಕೃತ ಸರ್ಕಾರಿ ವೆಬ್‌ಸೈಟ್ ಪರಿಶೀಲಿಸಿ."
        ),
        "Malayalam": (
            "നിങ്ങളുടെ ചോദ്യവുമായി ബന്ധപ്പെട്ട സർക്കാർ പദ്ധതികളുടെ വിവരങ്ങൾ "
            "ലഭ്യമായ ഡാറ്റയിൽ കണ്ടെത്താനായില്ല. ദയവായി കൂടുതൽ വ്യക്തമായ ചോദ്യം "
            "ചോദിക്കുക അല്ലെങ്കിൽ ഔദ്യോഗിക സർക്കാർ വെബ്സൈറ്റ് പരിശോധിക്കുക."
        ),
        "Marathi": (
            "तुमच्या प्रश्नाशी संबंधित सरकारी योजनांची माहिती उपलब्ध "
            "डेटामध्ये मिळाली नाही. कृपया अधिक स्पष्ट प्रश्न विचारा किंवा "
            "संबंधित अधिकृत सरकारी वेबसाइट तपासा."
        ),
        "Gujarati": (
            "તમારા પ્રશ્નને લગતી સરકારી યોજનાઓની માહિતી ઉપલબ્ધ ડેટામાં "
            "મળી નથી. કૃપા કરીને વધુ સ્પષ્ટ પ્રશ્ન પૂછો અથવા સંબંધિત "
            "સત્તાવાર સરકારી વેબસાઇટ તપાસો."
        ),
        "Bengali": (
            "আপনার প্রশ্নের সঙ্গে সম্পর্কিত সরকারি প্রকল্পের তথ্য উপলব্ধ "
            "ডেটায় পাওয়া যায়নি। অনুগ্রহ করে আরও নির্দিষ্ট প্রশ্ন করুন "
            "অথবা সংশ্লিষ্ট সরকারি ওয়েবসাইট দেখুন।"
        ),
        "Odia": (
            "ଆପଣଙ୍କ ପ୍ରଶ୍ନ ସହିତ ସମ୍ପର୍କିତ ସରକାରୀ ଯୋଜନାର ସୂଚନା "
            "ଉପଲବ୍ଧ ତଥ୍ୟରେ ମିଳିଲା ନାହିଁ। ଦୟାକରି ଅଧିକ ସ୍ପଷ୍ଟ ପ୍ରଶ୍ନ "
            "ପଚାରନ୍ତୁ କିମ୍ବା ସମ୍ପୃକ୍ତ ସରକାରୀ ୱେବସାଇଟ୍ ଯାଞ୍ଚ କରନ୍ତୁ।"
        ),
    }

    return messages.get(language, messages["English"])


def _extract_effective_profile(user_profile, question):
    """
    Extract a hypothetical beneficiary profile when the question
    explicitly describes someone other than the saved user.

    If extraction fails or the question does not describe another
    person, preserve the saved profile.
    """

    extraction_prompt = f"""
You extract beneficiary details for an Indian government-scheme
recommendation system.

SAVED USER PROFILE:
{json.dumps(user_profile, ensure_ascii=False, default=str)}

CURRENT QUESTION:
{question}

Determine whether the question explicitly describes a different
person, a hypothetical person, or a household whose circumstances
should be used to find schemes.

Return ONLY a valid JSON object with these keys:

{{
  "use_question_profile": true,
  "profile": {{
    "age": null,
    "state": null,
    "occupation": null,
    "income": null,
    "gender": null,
    "social_category": null,
    "education_level": null,
    "course": null,
    "disability": null,
    "nationality": null
  }}
}}

Rules:
1. Set use_question_profile to false when the question concerns the
   saved user's own circumstances or does not describe another
   beneficiary.
2. Set it to true only when another or hypothetical beneficiary is
   explicitly described.
3. Extract only facts stated in the question. Never copy missing
   values from the saved profile.
4. Use null for missing or ambiguous values.
5. Convert an explicitly stated income such as Rs. 1.8 lakh per year
   to 180000 only when its period and meaning are clear.
6. Keep state names and occupation/category values understandable
   to the existing eligibility system.
7. Do not infer gender, caste, income, disability, or eligibility.
8. If a question describes multiple household members, do not combine
   their ages, occupations, or other attributes into one person.
9. Return valid JSON only.
""".strip()

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=extraction_prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=350,
                temperature=0,
                response_mime_type="application/json",
            ),
        )

        raw_text = getattr(response, "text", None)

        if not raw_text or not raw_text.strip():
            return user_profile

        extracted = json.loads(raw_text.strip())

        if not isinstance(extracted, dict):
            return user_profile

        if extracted.get("use_question_profile") is not True:
            return user_profile

        profile = extracted.get("profile")

        if not isinstance(profile, dict):
            return user_profile

        # Only accept recognized fields, and preserve null for unknown
        # details rather than silently filling them from saved data.
        allowed_fields = {
            "age",
            "state",
            "occupation",
            "income",
            "gender",
            "social_category",
            "education_level",
            "course",
            "disability",
            "nationality",
        }

        effective_profile = {
            key: value
            for key, value in profile.items()
            if key in allowed_fields
        }

        # Eligibility code expects these core profile keys. Missing
        # details stay unknown rather than being copied from the user.
        for key in (
            "age",
            "state",
            "occupation",
            "income",
            "gender",
            "social_category",
        ):
            effective_profile.setdefault(key, None)

        return effective_profile

    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        # Do not break normal chat if profile extraction fails.
        return user_profile


def _build_scheme_context(results):
    """Build context from retrieved scheme documents."""

    context_parts = []

    documents = results.get("documents") or [[]]
    metadatas = results.get("metadatas") or [[]]

    documents = documents[0] if documents else []
    metadatas = metadatas[0] if metadatas else []

    for index, document in enumerate(documents):
        if not document or not str(document).strip():
            continue

        metadata = (
            metadatas[index]
            if index < len(metadatas) and metadatas[index]
            else {}
        )

        context_parts.append(
            f"""
Scheme {index + 1}
Name: {metadata.get("scheme_name") or "Not specified"}
State: {metadata.get("state") or "Not specified"}
Category: {metadata.get("category") or "Not specified"}
Official source: {metadata.get("official_source_url") or ""}

Information:
{str(document)[:5000]}
""".strip()
        )

    return "\n\n".join(context_parts)


def _build_prompt(user_profile, effective_profile, question, language, context):
    """Build a grounded prompt in the selected response language."""

    return f"""
You are Yojana Mitra, an assistant that helps people understand
Indian government schemes.

SAVED USER PROFILE:
{json.dumps(user_profile, ensure_ascii=False, default=str)}

PROFILE TO USE FOR THIS QUESTION:
{json.dumps(effective_profile, ensure_ascii=False, default=str)}

CURRENT QUESTION:
{question}

PROFILE RULES:
1. Use the profile to use for this question for eligibility analysis.
2. If the question describes a different person or a hypothetical
   beneficiary, do not substitute the saved user's details.
3. Do not combine details belonging to different people.
4. Treat missing profile values as unknown, not as proof of eligibility
   or ineligibility.
5. For questions about the saved user, use the saved profile.
6. For household questions, assess each described person separately
   when the available information permits it.

REQUIRED RESPONSE LANGUAGE: {language}

LANGUAGE REQUIREMENTS:
1. Write the complete answer in {language}.
2. Use natural, fluent, grammatically correct {language}.
3. Translate explanations, headings, benefits, eligibility details,
   and application instructions into {language}.
4. Keep official scheme names and URLs unchanged where appropriate.
5. Use the selected language throughout the entire answer.

RETRIEVED SCHEME INFORMATION:
{context}

ANSWERING INSTRUCTIONS:
1. Answer the current question directly.
2. Use only facts supported by the retrieved scheme information.
3. Do not invent schemes, benefits, eligibility criteria, income limits,
   age limits, documents, deadlines, or URLs.
4. Distinguish eligible, not eligible, and eligibility requiring
   additional information. Only make claims supported by the data.
5. Explain what needs verification when requirements are missing.
6. If multiple schemes are relevant, organize them clearly.
7. Include official source URLs when available.
8. Do not mention embeddings, ChromaDB, retrieval, prompts,
   or internal implementation details.
9. If the retrieved information does not support an answer, say so
   in {language} instead of guessing.
10. End with a brief reminder in {language} to verify current details
    through official government sources.

Return only the answer intended for the user.
""".strip()


def generate_answer(
    user_profile,
    question,
    language="English",
    top_k=3,
):
    """
    Retrieve relevant schemes and generate a grounded answer
    in the selected language.
    """

    if not isinstance(user_profile, dict):
        raise TypeError("user_profile must be a dictionary.")

    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string.")

    question = question.strip()

    if not isinstance(language, str) or not language.strip():
        language = "English"
    else:
        language = language.strip()

    if language not in SUPPORTED_LANGUAGES:
        language = "English"

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or top_k < 1
    ):
        raise ValueError("top_k must be a positive integer.")

    effective_profile = _extract_effective_profile(
        user_profile=user_profile,
        question=question,
    )

    results = personalized_search(
        user_profile=effective_profile,
        query=question,
        top_k=top_k,
    )

    if not isinstance(results, dict):
        raise TypeError(
            "personalized_search must return a dictionary."
        )

    context = _build_scheme_context(results)

    if not context.strip():
        return _fallback_message(language)

    prompt = _build_prompt(
        user_profile=user_profile,
        effective_profile=effective_profile,
        question=question,
        language=language,
        context=context,
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            max_output_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.2,
        ),
    )

    answer = getattr(response, "text", None)

    if not answer or not answer.strip():
        raise RuntimeError(
            "Gemini returned an empty response. Please try again."
        )

    return answer.strip()


if __name__ == "__main__":
    profile = {
        "age": 21,
        "state": "Telangana",
        "occupation": "Student",
        "income": 300000,
        "gender": "Male",
        "social_category": "General",
    }

    question = "What scholarship schemes may be relevant to me?"

    print("Generating Yojana Mitra response...")
    print("=" * 60)

    answer = generate_answer(
        user_profile=profile,
        question=question,
        language="Telugu",
        top_k=3,
    )

    print(answer)