# Change Review

Scope: all working tree changes since `HEAD` (`d0e50f6`), including tracked edits, the deleted reviewer agent, and the untracked hook script and Python version file.

## Summary

The README now reflects that only the market data component is implemented and gives a useful way to run its demo. The Python version pin matches the backend's `>=3.12` requirement. The Stop hook uses a content fingerprint to avoid rerunning unchanged reviews and propagates Codex failures. I found one small documentation inconsistency.

## Findings

### High

None.

### Medium

None.

### Low

1. **The project structure says all backend code lives in `app/`, but the documented runnable demo is outside it**: `README.md:66`
   The structure comment `backend/ # FastAPI uv project (all code in app/)` conflicts with the new Quick Start command, which runs `backend/market_data_demo.py`. This can mislead contributors about where executable backend code belongs. Update the comment to mention the demo script, or move the demo under `app/` and adjust the command.
