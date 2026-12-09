# Proposed local-first architecture

## Backend and existing CLI

FastAPI will expose the platform API. Pydantic will validate requests and describe responses. SQLAlchemy will map Python objects to a local SQLite database. SQLite stores the platform's structured data in a file and supports transactions, so a related set of inserts can succeed or roll back together.

Keep the existing `flakeguard.py` entry point and JSON workflow functional. The API should call the same JUnit parser and flakiness detector used by the CLI. An API service can translate stored rows into the detector's current input shape. Keep subprocess execution separate from report ingestion. Any later test execution feature should use an explicit local target and preserve pytest output and failures. Quarantine remains a user-confirmed review label with evidence.

Proposed records include repository scopes, runs, test identities, case outcomes, quarantine entries, and import provenance. Preserve the pytest exit code, observation order within a run, test durations, original diagnostics, and references to the XML reports. Scope test identities by repository. Keep revision and environment nullable for imported history that lacks this information.

## Frontend and later GitHub integration

Use React and TypeScript with Vite. React Router will handle navigation, TanStack Query will fetch and refresh API data, Tailwind CSS will provide styling, Recharts will plot history, Lucide React will provide icons, and Framer Motion can support transitions where they help communicate state. Use API responses for counts and connections. Represent empty, loading, and error states explicitly. Choose versions and verify compatibility during the authorized implementation stage.

Add GitHub REST access later through backend `httpx` calls. Keep authentication material on the backend, and derive repository and workflow data from real API results. Start with read-only integration and preserve enough provenance to trace imported results back to their origin.

## Proposed sequence

1. Establish a local backend foundation with configuration, database setup, request and response models, and deterministic tests.
2. Implement and verify legacy import and report ingestion. Verify stable identities and compare migrated detector output with the CLI.
3. Expose analysis and explicit quarantine actions through the API and connect the frontend to real data.
4. Add GitHub integration when authorized, then verify the local and integrated workflows end to end.

Each stage takes its scope from the user's next prompt.
