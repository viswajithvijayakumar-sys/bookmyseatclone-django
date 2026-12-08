import os
from googleapiclient.discovery import build


def search_youtube_trailers(movie_name):
    api_key = os.getenv('YOUTUBE_API_KEY')

    if not api_key:
        return []

    youtube = build('youtube', 'v3', developerKey=api_key)

    request = youtube.search().list(
        part='snippet',
        q=f'{movie_name} official trailer',
        type='video',
        maxResults=5
    )

    response = request.execute()

    trailers = []

    for item in response.get('items', []):
        video_id = item['id']['videoId']

        trailers.append({
            'title': item['snippet']['title'],
            'channel': item['snippet']['channelTitle'],
            'url': f'https://www.youtube.com/watch?v={video_id}'
        })

    return trailers