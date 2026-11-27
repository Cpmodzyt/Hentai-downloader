def main() -> None:
    """Run the HTTP API locally (development only)."""
    import uvicorn

    uvicorn.run("api.index:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    main()
