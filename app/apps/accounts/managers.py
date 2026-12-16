from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    def get_by_natural_key(self, username):
        return self.get(username=username.lower())

    def create_user(self, username, email, password=None, **fields):
        if not username or not email:
            raise ValueError("Username and email are required")
        user = self.model(username=username, email=email, **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_admin(self, username, email, password, **fields):
        fields.setdefault("must_change_password", True)
        return self.create_user(username, email, password, role=self.model.Role.ADMIN, **fields)

    def create_super_admin(self, username, email, password, **fields):
        fields.setdefault("must_change_password", True)
        return self.create_user(username, email, password, role=self.model.Role.SUPER_ADMIN, **fields)
