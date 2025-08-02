from rest_framework.authtoken.views import obtain_auth_token
from django.urls import path
from .views import RegisterView, LoginView, UploadAndProcessAudioView, UserExercisesView


urlpatterns = [
    path('api/register/', RegisterView.as_view()),
    path('api/login/', LoginView.as_view()),
    path('api/upload/', UploadAndProcessAudioView.as_view()),
    path('api/exercises/', UserExercisesView.as_view()),
    path('api/token/', obtain_auth_token),
]
