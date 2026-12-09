class JWTError(Exception):
    pass


class TokenError(JWTError):
    pass


class InvalidTokenTypeError(JWTError):
    pass


class PKCEError(Exception):
    pass


class InvalidPKCEChallengeError(PKCEError):
    pass


class InvalidPKCEVerifierError(PKCEError):
    pass
