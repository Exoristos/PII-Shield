"""Prompt templates for instructing AI to preserve anonymized tokens."""

PROMPT_TEMPLATE = (
    "Aşağıdaki metinde [KELIME_xxxx] şeklinde yer tutucular bulunmaktadır. "
    "Bu yer tutucular gerçek bilgilerin referansıdır. "
    "Lütfen bunları olduğu gibi koruyun, çevirmeyin, genişletmeyin veya özetlemeyin. "
    "Yer tutucuları metnin doğal bir parçası gibi, çevreleyen cümlenin diline ve "
    "gramerine uygun şekilde kullanın.\n\n"
)

PROMPT_TEMPLATE_EN = (
    "The text below contains placeholders in the form [WORD_xxxx]. "
    "These placeholders are references to actual information. "
    "Please keep them exactly as they are — do not translate, expand, or summarize them. "
    "Treat placeholders as natural parts of the text, adapting surrounding grammar "
    "as needed to the language of the sentence.\n\n"
)
