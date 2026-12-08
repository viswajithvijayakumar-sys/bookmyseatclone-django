
from movies.models import Movie, Genre, Language
from datetime import date
from django.db import transaction

movies_data = [
    {
        "name": "Manjummel Boys",
        "language": "Malayalam",
        "genres": ["Adventure", "Drama", "Thriller"],
        "release_date": date(2024, 2, 22),
        "duration": 135,
        "cast": "Soubin Shahir, Sreenath Bhasi, Balu Varghese, Ganapathi S. Poduval",
        "description": "A group of friends go on a trip to Kodaikanal, where an unexpected accident in the Guna Caves turns their journey into a dangerous rescue mission."
    },
    {
        "name": "2018: Everyone Is a Hero",
        "language": "Malayalam",
        "genres": ["Drama", "Thriller"],
        "release_date": date(2023, 5, 5),
        "duration": 150,
        "cast": "Tovino Thomas, Kunchacko Boban, Asif Ali, Lal, Aparna Balamurali",
        "description": "A disaster drama following people from different backgrounds as they face the devastating 2018 Kerala floods."
    },
    {
        "name": "Maharaja",
        "language": "Tamil",
        "genres": ["Action", "Thriller", "Crime"],
        "release_date": date(2024, 6, 14),
        "duration": 140,
        "cast": "Vijay Sethupathi, Anurag Kashyap, Mamta Mohandas, Abhirami",
        "description": "A barber approaches the police after his treasured dustbin goes missing, leading to a mysterious investigation."
    },
    {
        "name": "Jailer",
        "language": "Tamil",
        "genres": ["Action", "Comedy", "Crime"],
        "release_date": date(2023, 8, 10),
        "duration": 168,
        "cast": "Rajinikanth, Ramya Krishnan, Vinayakan, Tamannaah Bhatia, Mohanlal",
        "description": "A retired jailer takes on a dangerous criminal network after his family becomes involved in a series of events."
    },
    {
        "name": "12th Fail",
        "language": "Hindi",
        "genres": ["Drama"],
        "release_date": date(2023, 10, 27),
        "duration": 147,
        "cast": "Vikrant Massey, Medha Shankr, Anant V Joshi, Anshumaan Pushkar",
        "description": "A young man from a modest background struggles through the challenges of preparing for the civil services examination."
    },
    {
        "name": "Dangal",
        "language": "Hindi",
        "genres": ["Drama", "Sport"],
        "release_date": date(2016, 12, 23),
        "duration": 161,
        "cast": "Aamir Khan, Sakshi Tanwar, Fatima Sana Shaikh, Sanya Malhotra",
        "description": "A former wrestler trains his daughters to become competitive wrestlers and pursue their sporting dreams."
    },
    {
        "name": "Interstellar",
        "language": "English",
        "genres": ["Science Fiction", "Adventure", "Drama"],
        "release_date": date(2014, 11, 7),
        "duration": 168,
        "cast": "Matthew McConaughey, Anne Hathaway, Jessica Chastain, Michael Caine",
        "description": "A group of explorers travel through a wormhole in search of a new home for humanity."
    },
    {
        "name": "The Dark Knight",
        "language": "English",
        "genres": ["Action", "Crime", "Drama"],
        "release_date": date(2008, 7, 18),
        "duration": 152,
        "cast": "Christian Bale, Heath Ledger, Aaron Eckhart, Michael Caine",
        "description": "Batman faces a criminal mastermind who brings chaos to Gotham City."
    }
]

created_count = 0

with transaction.atomic():
    for data in movies_data:
        language, _ = Language.objects.get_or_create(
            name=data["language"]
        )

        movie, created = Movie.objects.get_or_create(
            name=data["name"],
            defaults={
                "image": "",
                "rating": 0.0,
                "cast": data["cast"],
                "description": data["description"],
                "duration": data["duration"],
                "release_date": data["release_date"],
            }
        )

        movie.language.add(language)

        genres = []
        for genre_name in data["genres"]:
            genre, _ = Genre.objects.get_or_create(
                name=genre_name
            )
            genres.append(genre)

        movie.genre.set(genres)

        if created:
            created_count += 1

print("New movies added:", created_count)
print("Total movies:", Movie.objects.count())
print("Total genres:", Genre.objects.count())
print("Total languages:", Language.objects.count())
