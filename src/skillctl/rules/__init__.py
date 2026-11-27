"""Explicit registry of lint rules."""

from skillctl.rules.base import Rule
from skillctl.rules.sk001_frontmatter import FrontmatterRule
from skillctl.rules.sk002_description import DescriptionRule
from skillctl.rules.sk003_length import LengthRule
from skillctl.rules.sk004_spec import SpecRule
from skillctl.rules.sk005_steps import StepsRule, VerifyRule
from skillctl.rules.sk007_recovery import RecoveryRule
from skillctl.rules.sk008_references import ReferencesRule
from skillctl.rules.sk009_mcp import McpRule
from skillctl.rules.sk010_marketplace import MarketplaceRule
from skillctl.rules.sk011_tier import TierEvidenceRule, TierRule

ALL_RULES: tuple[Rule, ...] = (
    FrontmatterRule(),
    DescriptionRule(),
    LengthRule(),
    SpecRule(),
    StepsRule(),
    VerifyRule(),
    RecoveryRule(),
    ReferencesRule(),
    McpRule(),
    MarketplaceRule(),
    TierRule(),
    TierEvidenceRule(),
)

__all__ = ["ALL_RULES", "Rule"]
