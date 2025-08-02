from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager


class UserManager(BaseUserManager):
    def create_user(self, email: str, name: str, password: str | None = None, fluency_level: str = 'beginner'):
        if not email:
            raise ValueError("Users must have an email")
        user = self.model(
            email=self.normalize_email(email),
            name=name,
            fluency_level=fluency_level
        )
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    FLUENCY_LEVELS = [
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced')
    ]

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255)
    fluency_level = models.CharField(
        max_length=20,
        choices=FLUENCY_LEVELS,
        default='beginner'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']


class TextSample(models.Model):
    text = models.TextField()
    correct_pronounce_file_path = models.FileField(
        upload_to='correct_pronunciations/'
    )
    created_at = models.DateTimeField(auto_now_add=True)


class Exercise(models.Model):
    MISTAKE_TYPES = [
        ('omission', 'Omission'),
        ('replacement', 'Replacement'),
        ('insertion', 'Insertion')
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.ForeignKey(TextSample, on_delete=models.CASCADE)

    # mistake_position = models.IntegerField()
    # mistake_type = models.CharField(max_length=20, choices=MISTAKE_TYPES)

    mistakes = models.JSONField(default=list)  # {"position": int, "type": str}

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
