from typing import Literal

Classification = Literal[
    "deferred_exchange", "reverse_exchange", "improvement_exchange", "general_consultation", "other_unclear"
]
Stage = Literal["exploring", "under_contract", "closing_scheduled", "sold", "unknown"]
ExchangeType = Literal["deferred", "reverse", "improvement", "unknown"]
SourceChannel = Literal["website", "email", "phone", "referral_partner", "other"]
ContactRole = Literal["investor", "broker", "cpa", "attorney", "title_escrow", "wealth_manager", "other"]
IdentificationStatus = Literal[
    "not_started", "in_progress", "submitted", "received_confirmed", "not_applicable", "unknown"
]
ReplacementStatus = Literal[
    "not_identified", "identified", "under_contract", "closing_scheduled", "closed", "unknown"
]
