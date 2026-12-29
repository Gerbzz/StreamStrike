#pragma once

// Isolated StreamStrike configuration root (%APPDATA%\StreamStrike on Windows,
// $XDG_CONFIG_HOME/StreamStrike or ~/.config/StreamStrike on Linux,
// ~/Library/Application Support/StreamStrike on macOS, or STREAMSTRIKE_CONFIG_DIR).
// Never reads, writes or migrates a user's stock obs-studio configuration directory.
#include <util/bmem.h>
#include <util/platform.h>

#include <cstdio>
#include <cstdlib>
#include <string>

namespace StreamStrikeConfig {
inline bool hasExplicitOverride()
{
	const char *overrideDir = std::getenv("STREAMSTRIKE_CONFIG_DIR");
	return overrideDir && *overrideDir;
}

inline std::string nonPortableRoot()
{
	const char *overrideDir = std::getenv("STREAMSTRIKE_CONFIG_DIR");
	if (overrideDir && *overrideDir) {
		std::string root(overrideDir);
		while (root.size() > 1 && (root.back() == '/' || root.back() == '\\'))
			root.pop_back();
		return root;
	}
	char base[512] = {};
	if (os_get_config_path(base, sizeof(base), "StreamStrike") > 0)
		return std::string(base);
	return {};
}

inline std::string resolvePath(const char *name)
{
	std::string root = nonPortableRoot();
	if (root.empty())
		return {};
	if (!name || !*name)
		return root;
	while (*name == '/' || *name == '\\')
		++name;
	if (!*name)
		return root;
#ifdef _WIN32
	constexpr char sep = '\\';
#else
	constexpr char sep = '/';
#endif
	root.push_back(sep);
	root.append(name);
	return root;
}

inline int getConfigPath(char *path, size_t size, const char *name)
{
	const std::string resolved = resolvePath(name);
	if (resolved.empty() || !path || size == 0)
		return -1;
	const int written = std::snprintf(path, size, "%s", resolved.c_str());
	if (written < 0 || static_cast<size_t>(written) >= size)
		return -1;
	return written;
}

inline char *getConfigPathPtr(const char *name)
{
	const std::string resolved = resolvePath(name);
	if (resolved.empty())
		return nullptr;
	return bstrdup(resolved.c_str());
}
} // namespace StreamStrikeConfig
