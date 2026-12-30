from tapedeck import updates


def main() -> None:
    updates.activate()

    # Imported afterwards, so that everything sees the version chosen above.
    from tapedeck import app

    app.main()


if __name__ == "__main__":
    main()
