// SPDX-License-Identifier: GPL-2.0-or-later
// Synchronizes Windows 10/11 native titlebar chrome (DWMWA_USE_IMMERSIVE_DARK_MODE
// and Windows 11 DWMWA_CAPTION_COLOR / DWMWA_TEXT_COLOR) with the active StreamStrike
// PWDS Dark Studio or PWDS Light Studio theme without introducing new link dependencies.
#pragma once

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <QApplication>
#include <QWidget>
#include <QWindow>

namespace StreamStrikeWinTheme {

using DwmSetWindowAttributeFn = HRESULT(WINAPI *)(HWND, DWORD, LPCVOID, DWORD);

inline DwmSetWindowAttributeFn loadDwmSetWindowAttribute()
{
	static DwmSetWindowAttributeFn fn = []() -> DwmSetWindowAttributeFn {
		HMODULE mod = GetModuleHandleW(L"dwmapi.dll");
		if (!mod)
			mod = LoadLibraryW(L"dwmapi.dll");
		if (!mod)
			return nullptr;
		return reinterpret_cast<DwmSetWindowAttributeFn>(
			GetProcAddress(mod, "DwmSetWindowAttribute"));
	}();
	return fn;
}

inline void applyToWidget(QWidget *widget, bool isDark)
{
	if (!widget || !widget->isWindow())
		return;
	QWindow *win = widget->windowHandle();
	if (!win)
		return;
	const HWND hwnd = reinterpret_cast<HWND>(win->winId());
	if (!hwnd)
		return;
	const auto fn = loadDwmSetWindowAttribute();
	if (!fn)
		return;

	const BOOL darkVal = isDark ? TRUE : FALSE;
	constexpr DWORD kUseImmersiveDarkMode = 20;
	constexpr DWORD kUseImmersiveDarkModeLegacy = 19;
	if (FAILED(fn(hwnd, kUseImmersiveDarkMode, &darkVal, sizeof(darkVal)))) {
		fn(hwnd, kUseImmersiveDarkModeLegacy, &darkVal, sizeof(darkVal));
	}

	// Windows 11 (22000+): harmonize titlebar surface & caption ink with PWDS Spotify-Dark / Neutral Light chrome.
	// Silently ignored on Windows 10 where attributes 35/36 are unsupported.
	constexpr DWORD kCaptionColor = 35;
	constexpr DWORD kTextColor = 36;
	const COLORREF caption = isDark ? RGB(0x00, 0x00, 0x00) : RGB(0xF2, 0xF2, 0xF2);
	const COLORREF textCol = isDark ? RGB(0xFF, 0xFF, 0xFF) : RGB(0x12, 0x12, 0x12);
	fn(hwnd, kCaptionColor, &caption, sizeof(caption));
	fn(hwnd, kTextColor, &textCol, sizeof(textCol));
}

inline void applyToAllTopLevel(bool isDark)
{
	for (QWidget *w : QApplication::topLevelWidgets()) {
		applyToWidget(w, isDark);
	}
}

} // namespace StreamStrikeWinTheme
#endif
