from rest_framework.authtoken.views import obtain_auth_token
from django.urls import path
from .views import RegisterView, LoginView, UploadAndProcessAudioView, UserExercisesView, TashkeelView, BuiltinExercisesView


urlpatterns = [
    path('api/register/', RegisterView.as_view()),
    path('api/login/', LoginView.as_view()),
    path('api/upload/', UploadAndProcessAudioView.as_view()),
    path('api/exercises/', UserExercisesView.as_view()),
    path('api/exercises/builtin', BuiltinExercisesView.as_view()),
    path('api/tashkeel/', TashkeelView.as_view()),
    # path('api/GroundTruth/', GroundTruthView.as_view()),
    path('api/token/', obtain_auth_token),
]
