import os
import json
from os import mkdir, listdir, remove
from django.contrib.auth import login, authenticate
from django.shortcuts import render
from django.conf import settings
from rest_framework import generics, status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.authtoken.models import Token
from google.generativeai import configure, GenerativeModel
import google.generativeai as genai
from json_repair import loads as repair_loads
from .models import User, TextSample, Exercise
from .serializers import RegisterSerializer, LoginSerializer, UserSerializer, ExerciseSerializer, TextSampleSerializer
from django.http import FileResponse
import re
from sequence_align.pairwise import alignment_score, hirschberg, needleman_wunsch
import sys
from MSA_phonetiser.phonetiser import findstress
import inspect
import codecs
import requests
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs import play


COLAB_URL = "https://798a271b791b.ngrok-free.app"


def build_prompt(text: str):

    prompt = f"""You are an expert Arabic text diacritizer and language corrector.

TASK: For This Arabic text, provide two outputs:
1. DIACRITIZED: Add harakat (تشكيل) to the original text without changing any letters or words
2. CORRECTED: If the text has errors, provide the corrected version with full diacritization. If already correct, leave empty.

EXAMPLE:
Input: "كتاب جميل"
Output: {{"input": "كتاب جميل", "output1": "كِتَابٌ جَمِيلٌ", "output2": ""}}

Input: "الولد يذهب المدرسة"
Output: {{"input": "الولد يذهب االمدرسة", "output1": "الْوَلَدُ يَذْهَبُ االْمَدْرَسَةَ", "output2": "الْوَلَدُ يَذْهَبُ إِلَى الْمَدْرَسَةِ"}}

RULES:
- output1: Only add harakat, keep everything else identical
- output2: Fix grammar/spelling errors, then add full harakat,don't return the same output1 if no correction. Empty string if no corrections needed
- Return ONLY a valid JSON array containing one object. No extra text.

TEXT TO PROCESS: "{text}"

Return ONLY a valid JSON array.
Format: [{{"input": "{text}", "output1": "diacritized", "output2": "corrected"}}]

JSON Response:"""

    return prompt


def return_diacretized_text(prompt, model):
    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.2
            )
        )
        json_data = parse_json_from_response(response.text)
        return json_data
        # results.extend(json_data)
        # results_df = pd.DataFrame(results)
    except Exception as e:
        print(f"Error : {e}")


def parse_json_from_response(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty or non-string response from LLM")

    cleaned = text.strip()
    cleaned = cleaned.strip('`')
    cleaned = cleaned.replace("```json", "").replace("```", "").strip()

    try:
        obj = repair_loads(cleaned)
    except Exception as e:
        raise ValueError(
            f"Failed to repair/parse JSON: {e}\nResponse snippet: {text[:500]}")

    if obj is None or obj == "" or (isinstance(obj, (list, dict)) and not obj):
        raise ValueError(
            f"Parsed object is empty.\nResponse snippet: {text[:500]}")

    return obj

class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            user = serializer.save()
            token, _ = Token.objects.get_or_create(user=user)

            return Response({
                'user': UserSerializer(user).data,
                'token': token.key
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(views.APIView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data)

        if serializer.is_valid():

            login(request, serializer.validated_data)

            user = authenticate(
                username=serializer.validated_data.email,
                password=request.data.get('password')
            )

            token, _ = Token.objects.get_or_create(user=user)

            return Response({
                "user": UserSerializer(serializer.validated_data).data,
                "token": token.key
            }, status=status.HTTP_200_OK)
            # return Response(serializer.validated_data.password)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UploadAndProcessAudioView(views.APIView):
    parser_classes = (MultiPartParser, FormParser)
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        uploaded_file = request.FILES.get('audio')
        input_text = request.data.get('text')

        if not uploaded_file or not input_text:
            return Response({'error': 'Missing audio or text'}, status=status.HTTP_400_BAD_REQUEST)

        user_uploads_path = os.path.join(settings.MEDIA_ROOT, 'user_uploads')
        list_dir = listdir(user_uploads_path)

        if str(user.id) not in list_dir:
            mkdir(user_uploads_path + fr'/{user.id}')

        uploaded_path = user_uploads_path + f'/{user.id}/{uploaded_file.name}'

        with open(f'{uploaded_path}', 'xb+') as f:
            for chunk in uploaded_file.chunks():
                f.write(chunk)

        data = {"text": input_text}
        # TODO Call AI Model API
        with open(uploaded_path, "rb") as f:
            files = {"file": f}
            response = requests.post(COLAB_URL+'/newwhisper/', files=files,data=data)

        correct_sound_response = requests.post(COLAB_URL+'/TTS/', data=data)

        correct_audio_path = os.path.join(settings.MEDIA_ROOT, 'correct_pronunciations')
        correct_audio_list_dir = listdir(correct_audio_path)

        if str(user.id) not in correct_audio_list_dir:
            mkdir(correct_audio_path + fr'/{user.id}')

        correct_audio_user_path = correct_audio_path + f"/{user.id}/{uploaded_file.name}"

        if correct_sound_response.status_code == 200:
            with open(f'{correct_audio_user_path}', 'xb+') as f:
                f.write(correct_sound_response.content)
        else:
            print("Error:", correct_sound_response.text)

        correct_phoneme_condition = response.json()['correct_phoneme_condition']
        correct_insertion_adjacent_flags = response.json()['correct_insertion_adjacent_flags']

        substitution_locations: dict[int, list[int]] = {}
        for a in range(len(correct_phoneme_condition)):
            try:
                s = correct_phoneme_condition[a].index('substitution')
                print(f'{a=}', s, sep='\t')
                substitution_locations[a] = [s]
                b = s+1
                while b <= len(correct_phoneme_condition[a]):
                    try:
                        s = correct_phoneme_condition[a][b:].index('substitution')
                        print(f'{b=}', s, sep='\t')
                        substitution_locations[a].append(b+s)
                        b = b+s+1
                        print(f'{b=}')
                        if b > len(correct_phoneme_condition[a]):
                            break
                    except:
                        break
            except:
                print('Extrenal loop')
                continue

        deletion_locations: dict[int, list[int]] = {}
        for a in range(len(correct_phoneme_condition)):
            try:
                s = correct_phoneme_condition[a].index('deletion')
                print(f'{a=}', s, sep='\t')
                deletion_locations[a] = [s]
                b = s+1
                while b <= len(correct_phoneme_condition[a]):
                    try:
                        s = correct_phoneme_condition[a][b:].index('deletion')
                        print(f'{b=}', s, sep='\t')
                        deletion_locations[a].append(b+s)
                        b = b+s+1
                        print(f'{b=}')
                        if b > len(correct_phoneme_condition[a]):
                            break
                    except:
                        break
            except:
                print('Extrenal loop')
                continue

        incorrect_locations: dict[int, list[int]] = {}
        for a in range(len(correct_phoneme_condition)):
            try:
                s = correct_phoneme_condition[a].index('incorrect')
                print(f'{a=}', s, sep='\t')
                incorrect_locations[a] = [s]
                b = s+1
                while b <= len(correct_phoneme_condition[a]):
                    try:
                        s = correct_phoneme_condition[a][b:].index('incorrect')
                        print(f'{b=}', s, sep='\t')
                        incorrect_locations[a].append(b+s)
                        b = b+s+1
                        print(f'{b=}')
                        if b > len(correct_phoneme_condition[a]):
                            break
                    except:
                        break
            except:
                print('Extrenal loop')
                continue

        insertion_locations: dict[int, list[int]] = {}
        for a in range(len(correct_insertion_adjacent_flags)):
            try:
                s = correct_insertion_adjacent_flags[a].index(1)
                print(f'{a=}', s, sep='\t')
                insertion_locations[a] = [s]
                b = s+1
                while b <= len(correct_insertion_adjacent_flags[a]):
                    try:
                        s = correct_insertion_adjacent_flags[a][b:].index(1)
                        print(f'{b=}', s, sep='\t')
                        insertion_locations[a].append(b+s)
                        b = b+s+1
                        print(f'{b=}')
                        if b > len(correct_insertion_adjacent_flags[a]):
                            break
                    except:
                        break
            except:
                print('Extrenal loop')
                continue

        text_sample = TextSample.objects.create(
            text=input_text,
            correct_pronounce_file_path=correct_audio_user_path
        )
        mock_mistakes = []

        for word, chars in substitution_locations.items():
            for char in chars:
                mock_mistakes.append({'position': {word: char}, 'type': 'replacement'})

        for word, chars in insertion_locations.items():
            for char in chars:
                mock_mistakes.append({'position': {word: char}, 'type': 'insertion'})

        for word, chars in insertion_locations.items():
            for char in chars:
                mock_mistakes.append({'position': {word: char}, 'type': 'insertion'})

        for word, chars in deletion_locations.items():
            for char in chars:
                mock_mistakes.append({'position': {word: char}, 'type': 'omission'})
        
        # response.json()['pred_truth_ipa']
        # ground_truth_phonemes = response.json()['ground_truth_phonemes']
        # for ground_truth_phoneme in ground_truth_phonemes:

        # mock_mistakes = [
        #     {'position': 3, 'type': 'omission'},
        #     {'position': 7, 'type': 'replacement'}
        # ]
        print(mock_mistakes)

        exercise = Exercise.objects.create(
            user=user,
            text=text_sample,
            mistakes=mock_mistakes
        )
        correct_audio_url = request.build_absolute_uri(text_sample.correct_pronounce_file_path.url)

        # return Response({
            # 'correct_pronunciations_url': request.build_absolute_uri(f'/media/{correct_audio_path}'),
        #     'corrections': mock_mistakes
        # })
        return Response({
            'exercise': ExerciseSerializer(exercise).data,
            'correct_pronounce_file': correct_audio_url.replace('/home/YSRABD/Backend/BackEnd/media',''),
            'response':response.json()
        }, status=status.HTTP_201_CREATED)


class UserExercisesView(generics.ListAPIView):
    serializer_class = ExerciseSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Exercise.objects.filter(user=self.request.user)


class TashkeelView(views.APIView):
    parser_classes = (MultiPartParser, FormParser)
    permission_classes = [IsAuthenticated]

    def post(self, request):
        os.environ["GEMINI_API_KEY"] = 'AIzaSyBwrkD8VclO5MfE5jBISIxoJ1T928Cu8hU'
        input_text = request.data.get('text')

        if not input_text:
            return Response({'error': 'Missing text'}, status=status.HTTP_400_BAD_REQUEST)

        prompt = build_prompt(input_text)
        configure(api_key=os.environ["GEMINI_API_KEY"])
        model = GenerativeModel("gemini-2.5-flash")

        text_with_harakat = return_diacretized_text(prompt, model)

        text_with_harakat[0]['output1'] = text_with_harakat[0]['output1'].strip('ًٌٍَُِّ')
        text_with_harakat[0]['output1'] = text_with_harakat[0]['output1'].replace('ٌ','')
        text_with_harakat[0]['output1'] = text_with_harakat[0]['output1'].replace('ً','')
        text_with_harakat[0]['output1'] = text_with_harakat[0]['output1'].replace('ٍ','')
        if len(text_with_harakat[0]['output2'])>0:
            text_with_harakat[0]['output2'] = text_with_harakat[0]['output2'].strip('ًٌٍَُِّ')
            text_with_harakat[0]['output2'] = text_with_harakat[0]['output2'].replace('ٌ','')
            text_with_harakat[0]['output2'] = text_with_harakat[0]['output2'].replace('ً','')
            text_with_harakat[0]['output2'] = text_with_harakat[0]['output2'].replace('ٍ','')


        return Response({
            'text_with_harakat': text_with_harakat
        }, status=status.HTTP_201_CREATED)


class BuiltinExercisesView(views.APIView):

    permission_classes = [IsAuthenticated]

    def get(self,request):

        fluency_level = request.user.fluency_level

        builtin_exercises_path = os.path.join(settings.MEDIA_ROOT, f'BuiltinExercises/{fluency_level}')
        builtin_exercises_list_dir = listdir(builtin_exercises_path)

        return Response({
            'path':request.build_absolute_uri(builtin_exercises_path).replace('/home/YSRABD/Backend/BackEnd',''),
            'files':builtin_exercises_list_dir
            })

# class GroundTruthView(views.APIView):
#     parser_classes = (MultiPartParser, FormParser)
#     permission_classes = [IsAuthenticated]

#     def post(self, request):
#         # phonemes, words_phonemes, utterancesPronuncations = groundTruth()
#         text = "إِنْ يَثْقَفُوكُمْ يَكُونُوا لَكُمْ أَعْدَاءً وَيَبْسُطُوا إِلَيْكُمْ أَيْدِيَهُمْ وَأَلْسِنَتَهُمْ بِالسُّوءِ وَوَدُّوا لَوْ تَكْفُرُونَ"
#         utterancesPronuncationsWithBoundaries, utterancesPronuncations, result,words_phonemes = get_phonemes(text)

#         return Response({
#             'utterancesPronuncationsWithBoundaries': utterancesPronuncationsWithBoundaries,
#             'words_phonemes': words_phonemes,
#             'utterancesPronuncations': utterancesPronuncations,
#             'result':result
#         }, status=status.HTTP_201_CREATED)


# def groundTruth():
#     # sys.path.append('MSA_phonetiser')
#     text = "إِنْ يَثْقَفُوكُمْ يَكُونُوا لَكُمْ أَعْدَاءً وَيَبْسُطُوا إِلَيْكُمْ أَيْدِيَهُمْ وَأَلْسِنَتَهُمْ بِالسُّوءِ وَوَدُّوا لَوْ تَكْفُرُونَ"
#     phonemes = utterancesPronuncationsWithBoundaries, utterancesPronuncations, result,words_phonemes = get_phonemes(text)
#     # print(words_phonemes)
#     # print(utterancesPronuncations)
#     return phonemes, words_phonemes, utterancesPronuncations
