from app import create_app

app = create_app()

if __name__ == "__main__":
    # The reloader would start the background queue loop twice.
    app.run(debug=True, use_reloader=False, port=5000)
