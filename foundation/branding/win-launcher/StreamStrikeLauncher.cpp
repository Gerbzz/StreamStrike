// SPDX-License-Identifier: GPL-2.0-or-later
// Native Windows root launcher for StreamStrike portable packages.
// Starts bin\64bit\obs64.exe with bin\64bit as its working directory so OBS
// resolves ..\..\data, ..\..\obs-plugins\64bit, and ..\..\portable_mode.txt
// cleanly when launched from PWDS Strike Launcher or Windows Explorer.
//
// Also wires:
// 1. First-run PWDS Dark Studio theme seeding into isolated StreamStrike config
//    (preserving any explicit user theme selection such as PWDS Light Studio).
// 2. Real `.streamstrike` project file association: imports `.streamstrike` JSON
//    via sibling `streamstrike-cli.exe install-obs` into the active StreamStrike
//    OBS scene collections directory and opens obs64.exe straight to that
//    collection and active scene (or surfaces a clear error on invalid files).

#include <windows.h>
#include <shellapi.h>

#include <algorithm>
#include <cwctype>
#include <fstream>
#include <sstream>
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

bool fileExists(const std::wstring &path)
{
	const DWORD attrs = GetFileAttributesW(path.c_str());
	return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

bool dirExists(const std::wstring &path)
{
	const DWORD attrs = GetFileAttributesW(path.c_str());
	return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0;
}

void ensureDirectoryTree(const std::wstring &path)
{
	if (path.empty() || dirExists(path))
		return;
	const std::wstring parent = parentDirectory(path);
	if (!parent.empty() && parent != path)
		ensureDirectoryTree(parent);
	CreateDirectoryW(path.c_str(), nullptr);
}

std::wstring getEnvVar(const wchar_t *name)
{
	const DWORD needed = GetEnvironmentVariableW(name, nullptr, 0);
	if (needed == 0)
		return {};
	std::vector<wchar_t> buf(needed);
	const DWORD written = GetEnvironmentVariableW(name, buf.data(), needed);
	if (written == 0)
		return {};
	return std::wstring(buf.data(), written);
}

std::wstring utf8ToWide(const std::string &utf8)
{
	if (utf8.empty())
		return {};
	const int len = MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), nullptr, 0);
	if (len <= 0)
		return {};
	std::wstring out(static_cast<std::size_t>(len), L'\0');
	MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), out.data(), len);
	return out;
}

bool endsWithInsensitive(const std::wstring &text, const std::wstring &suffix)
{
	if (text.size() < suffix.size())
		return false;
	const std::size_t offset = text.size() - suffix.size();
	for (std::size_t i = 0; i < suffix.size(); ++i) {
		if (std::towlower(text[offset + i]) != std::towlower(suffix[i]))
			return false;
	}
	return true;
}

std::wstring quoteWinArg(const std::wstring &arg)
{
	if (arg.empty())
		return L"\"\"";
	const bool needsQuotes = arg.find_first_of(L" \t\n\v\"") != std::wstring::npos;
	if (!needsQuotes)
		return arg;
	std::wstring quoted = L"\"";
	for (auto it = arg.begin();; ++it) {
		std::size_t backslashes = 0;
		while (it != arg.end() && *it == L'\\') {
			++it;
			++backslashes;
		}
		if (it == arg.end()) {
			quoted.append(backslashes * 2, L'\\');
			break;
		} else if (*it == L'"') {
			quoted.append(backslashes * 2 + 1, L'\\');
			quoted.push_back(L'"');
		} else {
			quoted.append(backslashes, L'\\');
			quoted.push_back(*it);
		}
	}
	quoted.push_back(L'"');
	return quoted;
}

bool hasPortableMarker(const std::wstring &rootDir)
{
	return fileExists(rootDir + L"\\portable_mode.txt") || fileExists(rootDir + L"\\portable_mode") ||
	       fileExists(rootDir + L"\\obs_portable_mode.txt") || fileExists(rootDir + L"\\obs_portable_mode");
}

std::wstring resolveConfigRoot(const std::wstring &rootDir, bool portableFlag)
{
	if (portableFlag)
		return rootDir + L"\\config";
	const std::wstring explicitOverride = getEnvVar(L"STREAMSTRIKE_CONFIG_DIR");
	if (!explicitOverride.empty())
		return explicitOverride;
	if (hasPortableMarker(rootDir))
		return rootDir + L"\\config";
	const std::wstring appdata = getEnvVar(L"APPDATA");
	if (!appdata.empty())
		return appdata + L"\\StreamStrike";
	return rootDir + L"\\config";
}

// Seeds PWDS Dark Studio as the initial theme in user.ini when no Theme has been configured yet.
// Never overwrites an existing [Appearance] Theme choice (e.g., PWDS Light Studio).
void ensureDefaultThemeSeeded(const std::wstring &rootDir, const std::wstring &configRoot)
{
	if (!fileExists(rootDir + L"\\data\\obs-studio\\themes\\PWDS_Dark_Studio.ovt"))
		return;
	const std::wstring obsDir = configRoot + L"\\obs-studio";
	const std::wstring userIni = obsDir + L"\\user.ini";
	ensureDirectoryTree(obsDir);

	if (!fileExists(userIni)) {
		std::ofstream out(userIni, std::ios::binary | std::ios::trunc);
		if (out.is_open()) {
			out << "[Appearance]\nTheme=com.pwds.StreamStrike.DarkStudio\n";
		}
		return;
	}

	std::ifstream in(userIni, std::ios::binary);
	if (!in.is_open())
		return;
	std::ostringstream ss;
	ss << in.rdbuf();
	in.close();
	const std::string content = ss.str();

	// Respect any already-configured Theme= key under [Appearance].
	std::istringstream lines(content);
	std::string line;
	bool inAppearance = false;
	bool hasAppearanceSection = false;
	bool hasThemeKey = false;
	while (std::getline(lines, line)) {
		while (!line.empty() && (line.back() == '\r' || line.back() == ' ' || line.back() == '\t'))
			line.pop_back();
		if (!line.empty() && line.front() == '[') {
			inAppearance = (line == "[Appearance]");
			if (inAppearance)
				hasAppearanceSection = true;
		} else if (inAppearance && line.rfind("Theme=", 0) == 0) {
			hasThemeKey = true;
			break;
		}
	}
	if (hasThemeKey)
		return;

	std::string updated;
	if (!hasAppearanceSection) {
		updated = content;
		if (!updated.empty() && updated.back() != '\n')
			updated.push_back('\n');
		updated += "\n[Appearance]\nTheme=com.pwds.StreamStrike.DarkStudio\n";
	} else {
		std::istringstream rewrite(content);
		bool inserted = false;
		while (std::getline(rewrite, line)) {
			const bool hadCr = !line.empty() && line.back() == '\r';
			std::string clean = hadCr ? line.substr(0, line.size() - 1) : line;
			updated += clean + "\n";
			if (!inserted && clean == "[Appearance]") {
				updated += "Theme=com.pwds.StreamStrike.DarkStudio\n";
				inserted = true;
			}
		}
	}
	std::ofstream out(userIni, std::ios::binary | std::ios::trunc);
	if (out.is_open())
		out.write(updated.data(), static_cast<std::streamsize>(updated.size()));
}

bool extractJsonStringField(const std::string &json, const std::string &key, std::string &valueOut)
{
	const std::string pattern = "\"" + key + "\"";
	std::size_t pos = json.find(pattern);
	if (pos == std::string::npos)
		return false;
	pos = json.find(':', pos + pattern.size());
	if (pos == std::string::npos)
		return false;
	pos = json.find('"', pos + 1);
	if (pos == std::string::npos)
		return false;
	++pos;
	std::string result;
	while (pos < json.size()) {
		const char ch = json[pos++];
		if (ch == '\\' && pos < json.size()) {
			const char esc = json[pos++];
			switch (esc) {
			case '"': result.push_back('"'); break;
			case '\\': result.push_back('\\'); break;
			case '/': result.push_back('/'); break;
			case 'n': result.push_back('\n'); break;
			case 'r': result.push_back('\r'); break;
			case 't': result.push_back('\t'); break;
			default: result.push_back(esc); break;
			}
		} else if (ch == '"') {
			valueOut = result;
			return true;
		} else {
			result.push_back(ch);
		}
	}
	return false;
}

bool runHiddenProcessCapture(
	const std::wstring &exePath,
	const std::wstring &cmdLine,
	const std::wstring &workDir,
	DWORD &exitCodeOut,
	std::string &outputOut)
{
	SECURITY_ATTRIBUTES sa{};
	sa.nLength = sizeof(sa);
	sa.bInheritHandle = TRUE;

	HANDLE readPipe = nullptr;
	HANDLE writePipe = nullptr;
	if (!CreatePipe(&readPipe, &writePipe, &sa, 0))
		return false;
	SetHandleInformation(readPipe, HANDLE_FLAG_INHERIT, 0);

	STARTUPINFOW si{};
	si.cb = sizeof(si);
	si.dwFlags = STARTF_USESTDHANDLES;
	si.hStdOutput = writePipe;
	si.hStdError = writePipe;
	si.hStdInput = nullptr;

	PROCESS_INFORMATION pi{};
	std::vector<wchar_t> mutableCmd(cmdLine.begin(), cmdLine.end());
	mutableCmd.push_back(L'\0');

	const BOOL started = CreateProcessW(
		exePath.c_str(),
		mutableCmd.data(),
		nullptr,
		nullptr,
		TRUE,
		CREATE_NO_WINDOW,
		nullptr,
		workDir.c_str(),
		&si,
		&pi);

	CloseHandle(writePipe);
	if (!started) {
		CloseHandle(readPipe);
		return false;
	}

	outputOut.clear();
	char chunk[1024];
	DWORD bytesRead = 0;
	while (ReadFile(readPipe, chunk, sizeof(chunk), &bytesRead, nullptr) && bytesRead > 0) {
		outputOut.append(chunk, bytesRead);
	}
	CloseHandle(readPipe);

	WaitForSingleObject(pi.hProcess, 30000);
	exitCodeOut = 1;
	GetExitCodeProcess(pi.hProcess, &exitCodeOut);
	CloseHandle(pi.hThread);
	CloseHandle(pi.hProcess);
	return true;
}

bool importStreamStrikeProject(
	const std::wstring &rootDir,
	const std::wstring &projectPath,
	const std::wstring &configRoot,
	std::wstring &collectionOut,
	std::wstring &sceneOut,
	std::wstring &errorOut)
{
	if (!fileExists(projectPath)) {
		errorOut = L"StreamStrike project file was not found:\n" + projectPath;
		return false;
	}

	const std::wstring cliExe = rootDir + L"\\streamstrike-cli.exe";
	if (!fileExists(cliExe)) {
		errorOut = L"StreamStrike project converter (streamstrike-cli.exe) was not found next to StreamStrike.exe.";
		return false;
	}

	const std::wstring cmdLine =
		quoteWinArg(cliExe) + L" install-obs " + quoteWinArg(projectPath) +
		L" --config-dir " + quoteWinArg(configRoot) + L" --json";

	DWORD exitCode = 1;
	std::string rawOutput;
	if (!runHiddenProcessCapture(cliExe, cmdLine, rootDir, exitCode, rawOutput)) {
		errorOut = L"Failed to invoke StreamStrike project converter (streamstrike-cli.exe).";
		return false;
	}
	if (exitCode != 0) {
		const std::wstring detail = utf8ToWide(rawOutput);
		errorOut = L"Could not import .streamstrike project:\n" +
			   (detail.empty() ? projectPath : detail);
		return false;
	}

	std::string collectionUtf8;
	std::string sceneUtf8;
	if (!extractJsonStringField(rawOutput, "collection_name", collectionUtf8) ||
	    !extractJsonStringField(rawOutput, "active_scene", sceneUtf8)) {
		errorOut = L"StreamStrike project converter returned an unexpected response.";
		return false;
	}

	collectionOut = utf8ToWide(collectionUtf8);
	sceneOut = utf8ToWide(sceneUtf8);
	return !collectionOut.empty() && !sceneOut.empty();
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

	int argc = 0;
	LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
	if (!argv)
		return 1;

	bool launcherCheck = false;
	bool importCheckOnly = false;
	bool waitForChild = false;
	bool noUi = false;
	bool portableFlag = false;
	bool hasExplicitCollection = false;
	bool hasExplicitScene = false;
	std::wstring streamstrikeProjectPath;
	std::vector<std::wstring> forwardedArgs;

	for (int i = 1; i < argc; ++i) {
		const std::wstring arg = argv[i];
		if (arg == L"--streamstrike-launcher-check") {
			launcherCheck = true;
		} else if (arg == L"--streamstrike-import-check") {
			importCheckOnly = true;
			noUi = true;
		} else if (arg == L"--streamstrike-wait") {
			waitForChild = true;
		} else if (arg == L"--streamstrike-no-ui") {
			noUi = true;
		} else if (arg == L"--portable" || arg == L"-p") {
			portableFlag = true;
			forwardedArgs.push_back(arg);
		} else if (arg == L"--collection") {
			hasExplicitCollection = true;
			forwardedArgs.push_back(arg);
		} else if (arg == L"--scene") {
			hasExplicitScene = true;
			forwardedArgs.push_back(arg);
		} else if (!arg.empty() && arg[0] != L'-' &&
			   endsWithInsensitive(arg, L".streamstrike") &&
			   streamstrikeProjectPath.empty()) {
			streamstrikeProjectPath = arg;
		} else {
			forwardedArgs.push_back(arg);
		}
	}
	LocalFree(argv);

	if (launcherCheck) {
		return fileExists(targetExe) ? 0 : 2;
	}

	const std::wstring configRoot = resolveConfigRoot(rootDir, portableFlag);

	std::wstring importedCollection;
	std::wstring importedScene;
	if (!streamstrikeProjectPath.empty()) {
		std::wstring importError;
		if (!importStreamStrikeProject(
			    rootDir,
			    streamstrikeProjectPath,
			    configRoot,
			    importedCollection,
			    importedScene,
			    importError)) {
			if (!noUi) {
				MessageBoxW(nullptr, importError.c_str(), L"StreamStrike", MB_OK | MB_ICONERROR);
			}
			return 3;
		}
		if (importCheckOnly) {
			return 0;
		}
	} else if (importCheckOnly) {
		return 4;
	}

	if (!fileExists(targetExe)) {
		if (!noUi) {
			const std::wstring msg = L"StreamStrike studio runtime was not found at:\n" + targetExe;
			MessageBoxW(nullptr, msg.c_str(), L"StreamStrike", MB_OK | MB_ICONERROR);
		}
		return 2;
	}

	ensureDefaultThemeSeeded(rootDir, configRoot);

	std::wstring childCmd = quoteWinArg(targetExe);
	for (const std::wstring &arg : forwardedArgs) {
		childCmd.push_back(L' ');
		childCmd += quoteWinArg(arg);
	}
	if (!importedCollection.empty() && !hasExplicitCollection) {
		childCmd += L" --collection " + quoteWinArg(importedCollection);
	}
	if (!importedScene.empty() && !hasExplicitScene) {
		childCmd += L" --scene " + quoteWinArg(importedScene);
	}
	if (!importedCollection.empty()) {
		childCmd += L" --disable-missing-files-check";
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
		if (!noUi) {
			const std::wstring msg =
				L"Failed to start StreamStrike engine (Win32 error " + std::to_wstring(err) + L").";
			MessageBoxW(nullptr, msg.c_str(), L"StreamStrike", MB_OK | MB_ICONERROR);
		}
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
