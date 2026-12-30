"""Vision Board 'brain' package: provider, spec, curate, compose.
UI-agnostic on purpose - a Streamlit app imports it today, a chat/MCP server
can import the same functions tomorrow."""

# On a corporate network, HTTPS is often routed through a company proxy whose
# root certificate lives in the OS trust store but NOT in Python's bundled one,
# causing SSL verification errors. `truststore` makes Python use the OS store
# (Windows/macOS/Linux) so verification STAYS ON against the right certificates.
# No-op if truststore isn't installed (e.g. on a clean hosting environment).
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

