import 'package:flutter/material.dart';

abstract final class RescueColors {
  static const white = Color(0xFFFFFFFF);
  static const canvas = Color(0xFFF8FAFC);
  static const green = Color(0xFF16A34A);
  static const safeBackground = Color(0xFFDCFCE7);
  static const safeText = Color(0xFF166534);
  static const red = Color(0xFFDC2626);
  static const blue = Color(0xFF2563EB);
  static const dangerBackground = Color(0xFFFEE2E2);
  static const amber = Color(0xFFF59E0B);
  static const warningBackground = Color(0xFFFEF3C7);
  static const text = Color(0xFF111827);
  static const secondaryText = Color(0xFF64748B);
  static const border = Color(0xFFE2E8F0);
}

ThemeData buildRescueTheme() {
  const scheme = ColorScheme(
    brightness: Brightness.light,
    primary: RescueColors.green,
    onPrimary: Colors.white,
    secondary: Color(0xFF2563EB),
    onSecondary: Colors.white,
    error: RescueColors.red,
    onError: Colors.white,
    surface: RescueColors.white,
    onSurface: RescueColors.text,
  );
  final outline = OutlineInputBorder(
    borderRadius: BorderRadius.circular(12),
    borderSide: const BorderSide(color: RescueColors.border),
  );
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    colorScheme: scheme,
    scaffoldBackgroundColor: RescueColors.canvas,
    fontFamily: 'Roboto',
    appBarTheme: const AppBarTheme(
      backgroundColor: RescueColors.white,
      foregroundColor: RescueColors.text,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: RescueColors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: RescueColors.border),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: RescueColors.white,
      labelStyle: const TextStyle(color: RescueColors.secondaryText),
      hintStyle: const TextStyle(color: Color(0xFF94A3B8)),
      border: outline,
      enabledBorder: outline,
      focusedBorder: outline.copyWith(
        borderSide: const BorderSide(color: RescueColors.green, width: 1.5),
      ),
      errorBorder: outline.copyWith(
        borderSide: const BorderSide(color: RescueColors.red),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 15),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(48, 52),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 50),
        foregroundColor: RescueColors.text,
        side: const BorderSide(color: RescueColors.border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: RescueColors.white,
      indicatorColor: RescueColors.safeBackground,
      labelTextStyle: WidgetStateProperty.resolveWith(
        (states) => TextStyle(
          color: states.contains(WidgetState.selected)
              ? RescueColors.safeText
              : RescueColors.secondaryText,
          fontSize: 11,
          fontWeight: states.contains(WidgetState.selected)
              ? FontWeight.w700
              : FontWeight.w500,
        ),
      ),
    ),
    dividerColor: RescueColors.border,
  );
}
