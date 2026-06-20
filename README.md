<<<<<<< HEAD
# Multi Agent Live Assist

Self-contained Live Assist backend and compatibility UI.

## Runtime

- Recommended Python: 3.11
- Install runtime dependencies: `python -m pip install -r requirements.txt`
- Run compatibility UI/API: `uvicorn main:app --reload`
- Run mature API: `PYTHONPATH=RAG uvicorn live_assist.api.app:app --reload`

The repository does not need `live-assist-mvp` or any sibling folder at runtime.

## Tests

For lightweight tests on newer Python versions where heavy RAG wheels may not
exist yet:

```bash
python -m pip install -r requirements-test.txt
PYTHONPATH=. pytest -q tests
```

Full advanced RAG runtime requires the heavier packages in `requirements.txt`.
=======
# Multi_agent-main
>>>>>>> a3eee3188b1dde4355156ee2432ecada9054f3f6
