// SPDX-License-Identifier: GPL-2.0-or-later
// Native Windows root launcher for StreamStrike portable packages.
// Starts bin\64bit\obs64.exe with bin\64bit as its working directory so OBS
// resolves ..\..\data, ..\..\obs-plugins\64bit, and ..\..\portable_mode.txt
// cleanly when launched from PWDS Strike Launcher or Windows Explorer.

#include <windows.h>

#include <cwchar>
#include <string>
#include <vector>

namespace {

std::wstring executablePath()
{
	std::vector<wchar_t> buffer(MAX_PATH);
	for (;;) {
		const DWORD copied = GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
		if (copied == 0)
			return {};
		if (copied < buffer.size() - 1)
			return std::wstring(buffer.data(), copied);
		if (buffer.size() >= 32768)
			return {};
		buffer.resize(buffer.size() * 2);
	}
}

std::wstring parentDirectory(const std::wstring &path)
{
	const std::wstring::size_type pos = path.find_last_of(L"\\/");
	if (pos == std::wstring::npos)
		return {};
	return path.substr(0, pos);
}

const wchar_t * rawTrailingArguments(const wchar_t *cmdLine)
{
	if (!cmdLine)
		return L"";
	const wchar_t *p = cmdLine;
	while (*p == L' ' || *p == L'\t')
		++p;
	if (*p == L'"') {
		++p;
		while (*p && *p != L'"')
			++p;
		if (*p == L'"')
			++p;
	} else {
		while (*p && *p != L' ' && *p != L'\t')
			++p;
	}
	return p;
}

bool hasFlag(const wchar_t *trailingArgs, const wchar_t *flag)
{
	if (!trailingArgs || !flag)
		return false;
	const std::size_t flagLen = std::wcslen(flag);
	const wchar_t *p = trailingArgs;
	while (*p) {
		while (*p == L' ' || *p == L'\t')
			++p;
		if (!*p)
			break;
		const wchar_t *start = p;
		if (*p == L'"') {
			++p;
			start = p;
			while (*p && *p != L'"')
				++p;
			const std::size_t len = static_cast<std::size_t>(p - start);
			if (len == flagLen && std::wcsncmp(start, flag, flagLen) == 0)
				return true;
			if (*p == L'"')
				++p;
		} else {
			while (*p && *p != L' ' && *p != L'\t')
				++p;
			const std::size_t len = static_cast<std::size_t>(p - start);
			if (len == flagLen && std::wcsncmp(start, flag, flagLen) == 0)
				return true;
		}
	}
	return false;
}

bool fileExists(const std::wstring &path)
{
	const DWORD attrs = GetFileAttributesW(path.c_str());
	return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

} // namespace

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int)
{
	const std::wstring selfPath = executablePath();
	const std::wstring rootDir = parentDirectory(selfPath);
	if (rootDir.empty())
		return 1;

	const std::wstring workDir = rootDir + L"\\bin\\64bit";
	const std::wstring targetExe = workDir + L"\\obs64.exe";
	const wchar_t *trailing = rawTrailingArguments(GetCommandLineW());

	if (hasFlag(trailing, L"--streamstrike-launcher-check")) {
		return fileExists(targetExe) ? 0 : 2;
	}

	if (!fileExists(targetExe)) {
		const std::wstring msg = L"StreamStrike studio runtime was not found at:\n" + targetExe;
		MessageBoxW(nullptr, msg.c_str(), L"StreamStrike", MB_OK | MB_ICONERROR);
		return 2;
	}

	const bool waitForChild = hasFlag(trailing, L"--streamstrike-wait");
	std::wstring childCmd = L"\"" + targetExe + L"\"";
	if (*trailing) {
		std::wstring filtered(trailing);
		const std::wstring waitToken = L"--streamstrike-wait";
		for (std::wstring::size_type pos = filtered.find(waitToken);
		     pos != std::wstring::npos;
		     pos = filtered.find(waitToken, pos)) {
			filtered.erase(pos, waitToken.size());
		}
		childCmd += filtered;
	}

	std::vector<wchar_t> mutableCmd(childCmd.begin(), childCmd.end());
	mutableCmd.push_back(L'\0');

	STARTUPINFOW si{};
	si.cb = sizeof(si);
	PROCESS_INFORMATION pi{};

	const BOOL started = CreateProcessW(
		targetExe.c_str(),
		mutableCmd.data(),
		nullptr,
		nullptr,
		FALSE,
		0,
		nullptr,
		workDir.c_str(),
		&si,
		&pi);

	if (!started) {
		const DWORD err = GetLastError();
		const std::wstring msg = L"Failed to start StreamStrike engine (Win32 error " + std::to_wstring(err) + L").";
		MessageBoxW(nullptr, msg.c_str(), L"StreamStrike", MB_OK | MB_ICONERROR);
		return static_cast<int>(err ? err : 1);
	}

	DWORD exitCode = 0;
	if (waitForChild) {
		WaitForSingleObject(pi.hProcess, INFINITE);
		GetExitCodeProcess(pi.hProcess, &exitCode);
	}

	CloseHandle(pi.hThread);
	CloseHandle(pi.hProcess);
	return static_cast<int>(exitCode);
}
