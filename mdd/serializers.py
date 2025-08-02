from django.contrib.auth import authenticate
from rest_framework import serializers
from .models import User, TextSample, Exercise


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            'id', 'name', 'email', 'fluency_level', 'created_at', 'updated_at'
        ]


class RegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['name', 'email', 'password', 'fluency_level']
        extra_kwargs = {'password': {'write_only': True}}

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        user = authenticate(**data)
        if not user:
            raise serializers.ValidationError("Invalid credentials")
        return user


class TextSampleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TextSample
        fields = '__all__'


class ExerciseSerializer(serializers.ModelSerializer):
    text = TextSampleSerializer(read_only=True)

    class Meta:
        model = Exercise
        fields = '__all__'
