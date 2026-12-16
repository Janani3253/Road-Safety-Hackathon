class AppConfig {
  const AppConfig._();

  static const apiMode = String.fromEnvironment(
    'API_MODE',
    defaultValue: 'mock',
  );
  static const apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );
  static const loginEndpoint = String.fromEnvironment(
    'AUTH_LOGIN_ENDPOINT',
    defaultValue: '/api/v1/auth/login',
  );
  static const registerEndpoint = String.fromEnvironment(
    'AUTH_REGISTER_ENDPOINT',
    defaultValue: '/api/v1/auth/register',
  );
  static const currentUserEndpoint = String.fromEnvironment(
    'AUTH_CURRENT_USER_ENDPOINT',
    defaultValue: '/api/v1/auth/me',
  );

  static bool get useMockAuth => apiMode.toLowerCase() != 'real';
}
