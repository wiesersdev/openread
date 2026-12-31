from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

from common.models import TimeStampedModel


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        from common.slugs import unique_handle

        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        name = (extra.pop("name", "") or "").strip()
        handle = extra.pop("handle", None) or unique_handle(name or email.split("@", 1)[0])
        user = self.model(email=email, name=name, handle=handle, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("name", "Admin")
        extra.setdefault("role", User.Role.ADMIN)
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    """A reader. They sign in with their email. `handle` is the public address."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"

    email = models.EmailField(max_length=255, unique=True)
    handle = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)

    tagline = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    languages = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    study_fields = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    photo = models.ImageField(upload_to="user_profiles/", max_length=255, blank=True)

    site_language = models.CharField(max_length=20, default="en")
    reading_languages = ArrayField(models.CharField(max_length=20), default=list, blank=True)

    class Welcome(models.TextChoices):
        PROFILE = "profile", "Profile"
        IMPORT = "import", "Import"
        DONE = "done", "Done"

    # New accounts fill in a profile and can import books. Existing accounts are already done.
    welcome = models.CharField(max_length=20, choices=Welcome.choices, default=Welcome.DONE)

    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        db_table = "users"
        constraints = [
            models.UniqueConstraint(Lower("email"), name="users_email_lower_unique"),
            models.CheckConstraint(
                condition=models.Q(role__in=["admin", "member"]),
                name="users_role_known",
            ),
        ]

    def __str__(self) -> str:
        return self.name or self.handle

    def get_absolute_url(self) -> str:
        return reverse("accounts:profile", kwargs={"handle": self.handle})

    @property
    def initials(self) -> str:
        parts = [part for part in self.name.split() if part]
        letters = "".join(part[0] for part in parts[:2])
        return letters.upper() or "?"

    @property
    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN
