from django.contrib.auth import login, authenticate
from django.shortcuts import render
from rest_framework import generics, status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.authtoken.models import Token
from .models import User, TextSample, Exercise
from .serializers import RegisterSerializer, LoginSerializer, UserSerializer, ExerciseSerializer, TextSampleSerializer
from os import mkdir, listdir, remove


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

        # return Response({'id':user.id})

        list_dir = listdir(r'.\media\user_uploads')
        # return Response(list_dir)
        if str(user.id) not in list_dir:
            mkdir(fr'.\media\user_uploads\{user.id}')

        # return Response(listdir(r'.\media\user_uploads'))

        uploaded_path = f'user_uploads/{user.id}/{uploaded_file.name}'
        with open(f'media/{uploaded_path}', 'xb+') as f:
            for chunk in uploaded_file.chunks():
                f.write(chunk)

        # TODO Call AI Model API
        correct_audio_path = f"correct_pronunciations/{user.id}/سأحمل_روحي_على_راحتي_عبدالرحيم_محمود.m4a"

        text_sample = TextSample.objects.create(
            text=input_text,
            correct_pronounce_file_path=correct_audio_path
        )

        mock_mistakes = [
            {'position': 3, 'type': 'omission'},
            {'position': 7, 'type': 'replacement'}
        ]

        exercise = Exercise.objects.create(
            user=user,
            text=text_sample,
            # mistake_position=mistake['position'],
            # mistake_type=mistake['type'],
            mistakes=mock_mistakes
        )
        correct_audio_url = request.build_absolute_uri(text_sample.correct_pronounce_file_path.url)

        # return Response({
            # 'correct_pronunciations_url': request.build_absolute_uri(f'/media/{correct_audio_path}'),
        #     'corrections': mock_mistakes
        # })
        return Response({
            'exercise': ExerciseSerializer(exercise).data,
            'correct_pronounce_file': correct_audio_url,
        }, status=status.HTTP_201_CREATED)


class UserExercisesView(generics.ListAPIView):
    serializer_class = ExerciseSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Exercise.objects.filter(user=self.request.user)
