#pragma once

// Opt-in native verification only. This never starts an OBS output or source.
#include "StreamStrikeBranding.hpp"

#include <QApplication>
#include <QAbstractButton>
#include <QAction>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QImageReader>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPointer>
#include <QScreen>
#include <QSystemTrayIcon>
#include <QTimer>
#include <QToolBar>
#include <QWidget>
#include <QWindow>

#include <memory>

namespace StreamStrikeCapture {
inline bool writeNew(const QString &path, const QByteArray &bytes)
{
	QFile file(path);
	if (!file.open(QIODevice::WriteOnly | QIODevice::NewOnly))
		return false;
	return file.write(bytes) == bytes.size() && file.flush();
}

inline bool saveNew(const QString &path, const QPixmap &pixels)
{
	QFile file(path);
	if (pixels.isNull() || !file.open(QIODevice::WriteOnly | QIODevice::NewOnly))
		return false;
	return pixels.save(&file, "PNG") && file.flush();
}

inline QByteArray fileSHA256(const QString &path)
{
	QFile file(path);
	if (!file.open(QIODevice::ReadOnly))
		return {};
	QCryptographicHash digest(QCryptographicHash::Sha256);
	if (!digest.addData(&file) || file.error() != QFileDevice::NoError)
		return {};
	return digest.result().toHex();
}

inline bool iconPixelReadback(const QPixmap &pixmap, QImage &pixels, QJsonObject &identity)
{
	if (pixmap.isNull() || pixmap.size() != QSize(16, 16))
		return false;
	pixels = pixmap.toImage().convertToFormat(QImage::Format_RGBA8888);
	QByteArray rgba;
	int nonTransparent = 0;
	for (int y = 0; y < pixels.height(); ++y) {
		const uchar *row = pixels.constScanLine(y);
		rgba.append(reinterpret_cast<const char *>(row), pixels.width() * 4);
		for (int x = 0; x < pixels.width(); ++x)
			nonTransparent += row[x * 4 + 3] != 0;
	}
	if (nonTransparent < 8)
		return false;
	identity = {{"width", pixels.width()}, {"height", pixels.height()},
		    {"nonTransparentPixels", nonTransparent},
		    {"rgbaSHA256", QString::fromLatin1(QCryptographicHash::hash(rgba, QCryptographicHash::Sha256).toHex())}};
	return true;
}

inline bool toolbarIconReadiness(QWidget *window, QJsonObject &readiness, QString &error)
{
	readiness = {};
	error.clear();
	if (!window) {
		error = QStringLiteral("actual toolbar window is missing");
		return false;
	}
	const QString resourcePath = QStringLiteral(":/res/images/plus.svg");
	const QByteArray resourceHash = fileSHA256(resourcePath);
	QImageReader reader(resourcePath);
	if (!QImageReader::supportedImageFormats().contains(QByteArrayLiteral("svg")) || !reader.canRead() ||
	    reader.read().isNull()) {
		error = QStringLiteral("original OBS SVG image reader is unavailable");
		return false;
	}
	if (resourceHash != "559bbcc914d0ee4a4c61f2af615f4cfac4100f90f93ac2de0b8a9cf3a4af9891") {
		error = QStringLiteral("original OBS plus SVG resource identity mismatch");
		return false;
	}
	QImage originalPixels;
	QJsonObject originalIdentity;
	if (!iconPixelReadback(QIcon(resourcePath).pixmap(16, 16), originalPixels, originalIdentity)) {
		error = QStringLiteral("original OBS SVG QIcon engine produced no visible pixels");
		return false;
	}
	QJsonObject buttons;
	// Pinned OBSBasic.ui assigns these actions to these toolbars. Qt creates the
	// actual button widgets; their own object names are not a stable source contract.
	const char *required[][2] = {{"scenesToolbar", "actionAddScene"}, {"sourcesToolbar", "actionAddSource"}};
	for (const auto &names : required) {
		const QString toolbarName = QString::fromLatin1(names[0]);
		const QString actionName = QString::fromLatin1(names[1]);
		auto toolbar = window->findChild<QToolBar *>(toolbarName);
		auto action = window->findChild<QAction *>(actionName);
		auto button = toolbar && action ? qobject_cast<QAbstractButton *>(toolbar->widgetForAction(action)) : nullptr;
		if (!button || !button->isVisible() || !button->isEnabled() || !action->isVisible() || !action->isEnabled()) {
			error = QStringLiteral("actual enabled toolbar button is missing or hidden: ") + toolbarName + '/' + actionName;
			return false;
		}
		QImage pixels;
		QJsonObject identity;
		if (!iconPixelReadback(button->icon().pixmap(QSize(16, 16), QIcon::Normal, QIcon::Off), pixels, identity)) {
			error = QStringLiteral("actual toolbar icon has no visible pixels: ") + toolbarName + '/' + actionName;
			return false;
		}
		// Yami.obt overrides icon-plus with Dark/plus.svg: identical geometry,
		// intentionally different fill. Check alpha shape without replacing theme color.
		for (int y = 0; y < 16; ++y) {
			for (int x = 0; x < 16; ++x) {
				if (pixels.constScanLine(y)[x * 4 + 3] != originalPixels.constScanLine(y)[x * 4 + 3]) {
					error = QStringLiteral("actual toolbar plus icon shape differs: ") + toolbarName + '/' + actionName;
					return false;
				}
			}
		}
		identity.insert(QStringLiteral("visible"), true);
		identity.insert(QStringLiteral("enabled"), true);
		identity.insert(QStringLiteral("alphaMatchesOriginal"), true);
		buttons.insert(toolbarName + '/' + actionName, identity);
	}
	readiness = {{"svgImageReader", true}, {"originalSvgResource", resourcePath},
		     {"originalSvgSHA256", QString::fromLatin1(resourceHash)}, {"originalSvgPixmap", originalIdentity},
		     {"toolbarButtons", buttons}};
	return true;
}

inline bool schedule(QWidget *window, QSystemTrayIcon *tray)
{
	const QByteArray requested = qgetenv("STREAMSTRIKE_CAPTURE_DIR");
	if (requested.isEmpty())
		return false;

	const QByteArray nonce = qgetenv("STREAMSTRIKE_CAPTURE_NONCE");
	bool validNonce = nonce.size() == 32;
	for (char value : nonce)
		validNonce = validNonce && ((value >= '0' && value <= '9') || (value >= 'a' && value <= 'f'));

	const QByteArray buildIdentity = qgetenv("STREAMSTRIKE_BUILD_IDENTITY");
	bool validBuildIdentity = buildIdentity.size() == 64;
	for (char value : buildIdentity)
		validBuildIdentity = validBuildIdentity && ((value >= '0' && value <= '9') || (value >= 'a' && value <= 'f'));

	const QString output = QString::fromLocal8Bit(requested);
	const QPointer<QWidget> guardedWindow(window);
	const QPointer<QSystemTrayIcon> guardedTray(tray);
	// The host must create an empty dedicated directory. Never overwrite old proof.
	const QFileInfo directory(output);
	const bool usableDirectory = directory.isAbsolute() && directory.isDir() && !directory.isSymLink() &&
				     QDir(output).entryList(QDir::AllEntries | QDir::NoDotAndDotDot |
							   QDir::Hidden | QDir::System).isEmpty();
	const auto fail = [guardedWindow, output, usableDirectory](const QString &reason) {
		qCritical("StreamStrike native verification failed: %s", qPrintable(reason));
		if (usableDirectory) {
			const QJsonObject failure{{"status", "failed"}, {"reason", reason}};
			writeNew(QDir(output).filePath("failure.json"), QJsonDocument(failure).toJson());
		}
		if (guardedWindow)
			guardedWindow->close(); // Follow normal OBS shutdown, never hard-exit it.
	};
	if (!validNonce) {
		QTimer::singleShot(0, qApp, [fail] { fail("capture nonce must be exactly 32 lowercase hex characters"); });
		return true;
	}
	if (!validBuildIdentity) {
		QTimer::singleShot(0, qApp, [fail] { fail("build identity must be exactly 64 lowercase hex characters"); });
		return true;
	}
	if (!usableDirectory || !guardedWindow || !guardedTray) {
		QTimer::singleShot(0, qApp, [fail] { fail("missing actual window/tray or empty output directory"); });
		return true;
	}

	// Wait on native exposure rather than capture a widget reconstruction.
	auto attempts = std::make_shared<int>(0);
	auto timer = new QTimer(window);
	timer->setInterval(100);
	QObject::connect(timer, &QTimer::timeout, window,
			 [timer, attempts, guardedWindow, guardedTray, output, nonce, buildIdentity, fail] {
		if (!guardedWindow || !guardedTray) {
			timer->stop();
			fail("actual window or tray disappeared");
			return;
		}
		const QString platform = QGuiApplication::platformName();
		const bool supportedNativePlatform =
			platform == QStringLiteral("xcb") || platform == QStringLiteral("windows") ||
			platform == QStringLiteral("cocoa") || platform == QStringLiteral("wayland");
		if (!supportedNativePlatform) {
			timer->stop();
			fail(QStringLiteral("native GUI platform (xcb/windows/cocoa/wayland) required; got ") + platform);
			return;
		}
		const bool frameReady = platform == QStringLiteral("windows")
						? (guardedWindow->frameGeometry().height() >= guardedWindow->height() &&
						   guardedWindow->width() >= 800 && guardedWindow->height() >= 500)
						: (guardedWindow->frameGeometry().height() > guardedWindow->height());
		const bool ready = guardedWindow->isVisible() && guardedWindow->windowHandle() &&
				   guardedWindow->windowHandle()->isExposed() && guardedWindow->screen() &&
				   frameReady && QSystemTrayIcon::isSystemTrayAvailable() && guardedTray->isVisible() &&
				   !QApplication::activeModalWidget();
		if (!ready) {
			if (++*attempts >= 600) {
				timer->stop();
				fail("native exposure/tray/modal readiness timed out");
			}
			return;
		}
		timer->stop();
		QJsonObject uiIconReadiness;
		QString uiIconError;
		if (!toolbarIconReadiness(guardedWindow, uiIconReadiness, uiIconError)) {
			fail(uiIconError);
			return;
		}

		const QByteArray executableHash = fileSHA256(QCoreApplication::applicationFilePath());
		if (executableHash.isEmpty()) {
			fail("actual running executable could not be hashed");
			return;
		}

		QFile resource(QStringLiteral(":/res/images/streamstrike.png"));
		if (!resource.open(QIODevice::ReadOnly)) {
			fail("compiled master resource unreadable");
			return;
		}
		const QByteArray bytes = resource.readAll();
		const QByteArray hash = QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex();
		if (hash != "ea1db3fd552de57b80f36106a2188c48e0f06d1adbdd106ec3dda63c26ecd79a") {
			fail("compiled master resource identity mismatch");
			return;
		}
		if (!guardedWindow->windowTitle().startsWith(QStringLiteral("StreamStrike"))) {
			fail("actual window title is not the branded StreamStrike frontend");
			return;
		}

		const QPixmap applicationIcon = qApp->windowIcon().pixmap(256, 256);
		const QPixmap windowIcon = guardedWindow->windowIcon().pixmap(256, 256);
		const QIcon originalTray = guardedTray->icon();
		const QPixmap idle = originalTray.pixmap(256, 256);
		// Presentation-only state readbacks on the ACTUAL tray object. Do not call
		// OnActivate/PauseRecording: those methods change media/output state.
		guardedTray->setIcon(StreamStrikeBranding::trayIcon(StreamStrikeBranding::State::Active));
		const QPixmap active = guardedTray->icon().pixmap(256, 256);
		guardedTray->setIcon(StreamStrikeBranding::trayIcon(StreamStrikeBranding::State::Paused));
		const QPixmap paused = guardedTray->icon().pixmap(256, 256);
		guardedTray->setIcon(originalTray);
		const QImage expected = StreamStrikeBranding::icon().pixmap(256, 256).toImage();
		if (applicationIcon.isNull() || windowIcon.isNull() || idle.isNull() || active.isNull() ||
		    paused.isNull() || applicationIcon.toImage() != expected || windowIcon.toImage() != expected ||
		    idle.toImage() != expected || active.toImage() == paused.toImage() || active.toImage() == expected ||
		    paused.toImage() == expected) {
			fail("actual application/window/tray resource or status pixels differ");
			return;
		}

		const WId id = guardedWindow->winId();
		const QRect frame = guardedWindow->frameGeometry();
		if (platform != QStringLiteral("windows") && !guardedWindow->screen()->geometry().contains(frame)) {
			fail("native window frame is not fully inside the capture screen");
			return;
		}
		// Read the actual native window/root framebuffer region without widget reconstruction.
		const QPixmap native =
			platform == QStringLiteral("windows")
				? guardedWindow->screen()->grabWindow(id)
				: guardedWindow->screen()->grabWindow(0, frame.x(), frame.y(), frame.width(),
								      frame.height());
		if (native.isNull() || native.width() < 800 || native.height() < 500) {
			fail("native window framebuffer is missing or unexpectedly small");
			return;
		}
		const QDir dir(output);
		bool saved = writeNew(dir.filePath("resource.png"), bytes);
		saved = saveNew(dir.filePath("application-icon.png"), applicationIcon) && saved;
		saved = saveNew(dir.filePath("window-icon.png"), windowIcon) && saved;
		saved = saveNew(dir.filePath("tray-icon.png"), idle) && saved;
		saved = saveNew(dir.filePath("state-active.png"), active) && saved;
		saved = saveNew(dir.filePath("state-paused.png"), paused) && saved;
		saved = saveNew(dir.filePath("native.png"), native) && saved;
		if (!saved) {
			fail("one or more native artifacts could not be written without overwrite");
			return;
		}
		QJsonObject artifactHashes;
		const char *artifactNames[] = {"resource.png", "application-icon.png", "window-icon.png", "tray-icon.png",
					       "state-active.png", "state-paused.png", "native.png"};
		for (const char *name : artifactNames) {
			const QByteArray artifactHash = fileSHA256(dir.filePath(QString::fromLatin1(name)));
			if (artifactHash.isEmpty()) {
				fail("saved native artifact could not be hashed");
				return;
			}
			artifactHashes.insert(QString::fromLatin1(name), QString::fromLatin1(artifactHash));
		}
		const QJsonObject receipt{{"status", "captured"},
			{"captureNonce", QString::fromLatin1(nonce)},
			{"buildIdentitySHA256", QString::fromLatin1(buildIdentity)},
			{"executableSHA256", QString::fromLatin1(executableHash)},
			{"artifactSHA256", artifactHashes},
			{"uiIconReadiness", uiIconReadiness},
			{"kind", "native-window-framebuffer"},
			{"platform", QGuiApplication::platformName()},
			{"title", guardedWindow->windowTitle()},
			{"width", native.width()}, {"height", native.height()},
			{"resourceSHA256", QString::fromLatin1(hash)},
			{"nativeWindowId", QString::number(static_cast<qulonglong>(id))},
			{"captureMethod",
			 platform == QStringLiteral("windows") ? QStringLiteral("QScreen::grabWindow(winId)")
							       : QStringLiteral("QScreen::grabWindow(root,frameGeometry)")},
			{"captureRegion", QJsonArray{frame.x(), frame.y(), native.width(), native.height()}},
			{"trayAvailable", QSystemTrayIcon::isSystemTrayAvailable()},
			{"trayVisible", guardedTray->isVisible()},
			{"iconStateProof", "actual-tray-object-presentation-only"},
			{"capturedUTC", QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs)}};
		if (!writeNew(dir.filePath("runtime.json"), QJsonDocument(receipt).toJson())) {
			fail("native capture receipt could not be written");
			return;
		}
		guardedWindow->close();
	});
	timer->start();
	return true;
}
} // namespace StreamStrikeCapture
