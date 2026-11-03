import requests


def get_weather(city):
    location_response = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1},
        timeout=10,
    )
    location_response.raise_for_status()
    locations = location_response.json().get("results", [])

    if not locations:
        return {"error": "도시를 찾을 수 없습니다."}

    location = locations[0]

    weather_response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code",
            "timezone": "auto",
        },
        timeout=10,
    )
    weather_response.raise_for_status()

    return {
        "city": location["name"],
        "country": location["country"],
        "current": weather_response.json()["current"],
    }