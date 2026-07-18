#include "blacksheep_analysis_model.h"

#include <QDateTime>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMutexLocker>
#include <QRegularExpression>
#include <QSaveFile>
#include <QSet>
#include <QTextCodec>
#include <QTextStream>
#include <QStringList>
#include <algorithm>

#include "pv/data/session.h"
#include "pv/static/data_service.h"
#include "pv/static/util.h"

namespace {

QString csvEscape(QString value)
{
    value.replace('"', "\"\"");
    return '"' + value + '"';
}

QVariantMap parseFrequencyAnnotation(const QString &text)
{
    static const QRegularExpression profiledExpression(
                "^CH(\\d{3}|\\?) \\| ([0-9]+(?:\\.[0-9]+)?) MHz "
                "\\| FRF=0x([0-9A-Fa-f]{6}) \\| (.+) "
                "\\| PROFILE=(far|medium|near|unknown) \\| KEY=(.+)$");
    static const QRegularExpression legacyExpression(
                "^CH(\\d{3}|\\?) \\| ([0-9]+(?:\\.[0-9]+)?) MHz "
                "\\| FRF=0x([0-9A-Fa-f]{6}) \\| (.+)$");

    QVariantMap result;
    QRegularExpressionMatch match = profiledExpression.match(text);
    const bool hasProfile = match.hasMatch();
    if (!hasProfile)
        match = legacyExpression.match(text);
    if (!match.hasMatch())
        return result;

    result["channel"] = match.captured(1) == "?" ? -1 : match.captured(1).toInt();
    result["frequencyMhz"] = match.captured(2).toDouble();
    result["frf"] = match.captured(3).toUpper();
    result["mode"] = match.captured(4);
    result["rangeProfile"] = hasProfile ? match.captured(5) : "unknown";
    result["profileKey"] = hasProfile ? match.captured(6).trimmed() : QString();
    return result;
}

QVariantMap parseProfileAnnotation(const QString &text)
{
    static const QRegularExpression profileExpression(
                "^PROFILE (far|medium|near|unknown) \\| rate=([^|]+) "
                "\\| period=([^|]+) \\| key=([^|]+) \\| config=(.*)$");
    const QRegularExpressionMatch match = profileExpression.match(text);
    QVariantMap result;
    if (!match.hasMatch())
        return result;

    const QString rateText = match.captured(2).trimmed();
    const QString periodText = match.captured(3).trimmed();
    result["rangeProfile"] = match.captured(1);
    result["rateHz"] = rateText == "?" ? 0.0 : rateText.section(' ', 0, 0).toDouble();
    result["periodMs"] = periodText == "?" ? 0.0 : periodText.section(' ', 0, 0).toDouble();
    result["profileKey"] = match.captured(4).trimmed();
    result["config"] = match.captured(5).trimmed();
    return result;
}

QString profileDisplayName(const QString &profile)
{
    if (profile == "far")
        return "Long range / 4 Hz";
    if (profile == "medium")
        return "Medium range / 50 Hz";
    if (profile == "near")
        return "Near range / 150 Hz";
    return "Unknown profile";
}

QJsonObject parseActivity(const BlackSheepActivityEvent &activity)
{
    QJsonObject parsed;

    if (activity.type == 0) {
        static const QRegularExpression operationExpression(
                    "^(READ|WRITE) 0x([0-9A-Fa-f]{2}), (\\d+) byte\\(s\\)$");
        const QRegularExpressionMatch match = operationExpression.match(activity.text);
        if (match.hasMatch()) {
            parsed["operation"] = match.captured(1);
            parsed["address"] = "0x" + match.captured(2).toUpper();
            parsed["byte_count"] = match.captured(3).toInt();
        }
    } else if (activity.type == 1) {
        static const QRegularExpression registerExpression(
                    "(?:^|;\\s*)0x([0-9A-Fa-f]{2})\\s+([^:;]+):\\s+"
                    "([0-9A-Fa-f]{2})(?:\\s+->\\s+([0-9A-Fa-f]{2}))?");
        QJsonArray registers;
        QRegularExpressionMatchIterator iterator = registerExpression.globalMatch(activity.text);
        while (iterator.hasNext()) {
            const QRegularExpressionMatch match = iterator.next();
            QJsonObject item;
            item["address"] = "0x" + match.captured(1).toUpper();
            item["name"] = match.captured(2).trimmed();
            if (match.captured(4).isEmpty()) {
                item["value"] = "0x" + match.captured(3).toUpper();
            } else {
                item["old_value"] = "0x" + match.captured(3).toUpper();
                item["new_value"] = "0x" + match.captured(4).toUpper();
            }
            registers.append(item);
        }
        if (!registers.isEmpty())
            parsed["registers"] = registers;
    } else if (activity.type == 2) {
        QJsonArray details;
        for (QString detail : activity.text.split(';', Qt::SkipEmptyParts))
            details.append(detail.trimmed());
        parsed["details"] = details;
    } else if (activity.type == 3) {
        const QVariantMap frequency = parseFrequencyAnnotation(activity.text);
        if (!frequency.isEmpty()) {
            if (frequency.value("channel").toInt() < 0)
                parsed["channel"] = QJsonValue::Null;
            else
                parsed["channel"] = frequency.value("channel").toInt();
            const double frequencyMhz = frequency.value("frequencyMhz").toDouble();
            parsed["frequency_hz"] = frequencyMhz * 1000000.0;
            parsed["frequency_mhz"] = frequencyMhz;
            parsed["frf"] = "0x" + frequency.value("frf").toString();
            parsed["mode"] = frequency.value("mode").toString();
            parsed["range_profile"] = frequency.value("rangeProfile").toString();
            parsed["profile_key"] = frequency.value("profileKey").toString();
        }
    } else if (activity.type == 4) {
        static const QRegularExpression fifoExpression(
                    "^(TX|RX) FIFO (\\d+) B:\\s*(.*)$");
        const QRegularExpressionMatch match = fifoExpression.match(activity.text);
        if (match.hasMatch()) {
            parsed["direction"] = match.captured(1);
            parsed["byte_count"] = match.captured(2).toInt();
            parsed["payload_hex"] = match.captured(3).trimmed();
        }
    } else if (activity.type == 5) {
        parsed["warning"] = activity.text;
    } else if (activity.type == 6) {
        const QVariantMap profile = parseProfileAnnotation(activity.text);
        if (!profile.isEmpty()) {
            parsed["range_profile"] = profile.value("rangeProfile").toString();
            parsed["rate_hz"] = profile.value("rateHz").toDouble();
            parsed["period_ms"] = profile.value("periodMs").toDouble();
            parsed["profile_key"] = profile.value("profileKey").toString();
            parsed["config"] = profile.value("config").toString();
        }
    }

    return parsed;
}

QString jsonCompact(const QJsonValue &value)
{
    if (value.isUndefined() || value.isNull())
        return QString();
    QJsonDocument document;
    if (value.isArray())
        document.setArray(value.toArray());
    else if (value.isObject())
        document.setObject(value.toObject());
    else
        return value.toVariant().toString();
    return QString::fromUtf8(document.toJson(QJsonDocument::Compact));
}

}

BlackSheepAnalysisModel::BlackSheepAnalysisModel(QObject *parent)
    : QAbstractListModel(parent)
{
}

void BlackSheepAnalysisModel::init(const QString &sessionID)
{
    m_sessionID = sessionID;
    m_session = DataService::getInstance()->getSession(sessionID);
    refresh();
}

void BlackSheepAnalysisModel::resetStatistics()
{
    m_active = false;
    m_readCount = 0;
    m_writeCount = 0;
    m_txPacketCount = 0;
    m_rxPacketCount = 0;
    m_txByteCount = 0;
    m_rxByteCount = 0;
    m_modeTransitionCount = 0;
    m_uniqueChannelCount = 0;
    m_minFrequencyMhz = 0;
    m_maxFrequencyMhz = 0;
    m_averageHopIntervalMs = 0;
    m_currentMode = "--";
    m_currentChannelText = "--";
    m_currentFrequencyText = "--";
    m_currentFrf = "--";
    m_bitrateText = "--";
    m_deviationText = "--";
    m_bandwidthText = "--";
    m_powerText = "--";
    m_packetText = "--";
    m_lastWarning = "--";
    m_warningCount = 0;
    m_recentOperations.clear();
    m_currentRangeMode = "unknown";
    m_currentUpdateRateHz = 0;
    m_rangeProfiles.clear();
}

void BlackSheepAnalysisModel::processAnnotation(
        const DecodeRowData &data, qint32 multiply,
        QVector<BlackSheepFrequencyEvent> &events,
        QVector<BlackSheepActivityEvent> &activities)
{
    const qint64 startNs = data.start * static_cast<qint64>(multiply);
    static const char *activityKinds[] = {"SPI", "REG", "PARAM", "FREQ", "FIFO", "WARN", "PROFILE"};
    if (data.type >= 0 && data.type <= 6 && !data.longText.isEmpty()) {
        BlackSheepActivityEvent activity;
        activity.startNs = startNs;
        activity.type = data.type;
        activity.kind = QString::fromLatin1(activityKinds[data.type]);
        activity.text = data.longText;
        activities.append(activity);
    }

    if (data.type == 0) {
        if (data.longText.startsWith("READ "))
            ++m_readCount;
        else if (data.longText.startsWith("WRITE "))
            ++m_writeCount;
        return;
    }

    if (data.type == 2) {
        if (data.longText.contains("mode "))
            ++m_modeTransitionCount;
        return;
    }

    if (data.type == 5) {
        ++m_warningCount;
        return;
    }

    if (data.type == 4) {
        static const QRegularExpression fifoExpression(
                    "^(TX|RX) FIFO (\\d+) B:");
        const QRegularExpressionMatch match = fifoExpression.match(data.longText);
        if (match.hasMatch()) {
            const int byteCount = match.captured(2).toInt();
            if (match.captured(1) == "TX") {
                ++m_txPacketCount;
                m_txByteCount += byteCount;
            } else {
                ++m_rxPacketCount;
                m_rxByteCount += byteCount;
            }
        }
        return;
    }

    if (data.type != 3)
        return;

    const QVariantMap frequency = parseFrequencyAnnotation(data.longText);
    if (frequency.isEmpty())
        return;

    BlackSheepFrequencyEvent event;
    event.sequence = 0;
    event.channel = frequency.value("channel").toInt();
    event.startNs = startNs;
    event.frequencyHz = qRound64(frequency.value("frequencyMhz").toDouble() * 1000000.0);
    event.frf = frequency.value("frf").toString();
    event.mode = frequency.value("mode").toString();
    event.rangeProfile = frequency.value("rangeProfile").toString();
    event.profileKey = frequency.value("profileKey").toString();
    events.append(event);
}

void BlackSheepAnalysisModel::updateRadioState(const BlackSheepActivityEvent &activity)
{
    if (activity.type == 3) {
        const QVariantMap frequency = parseFrequencyAnnotation(activity.text);
        if (!frequency.isEmpty()) {
            const int channel = frequency.value("channel").toInt();
            m_currentChannelText = channel < 0 ? "CH?" : QString("CH%1").arg(channel, 3, 10, QChar('0'));
            m_currentFrequencyText = QString::number(frequency.value("frequencyMhz").toDouble(), 'f', 6) + " MHz";
            m_currentFrf = "0x" + frequency.value("frf").toString();
            m_currentMode = frequency.value("mode").toString();
        }
        return;
    }

    if (activity.type == 6) {
        const QVariantMap profile = parseProfileAnnotation(activity.text);
        if (!profile.isEmpty()) {
            m_currentRangeMode = profile.value("rangeProfile").toString();
            m_currentUpdateRateHz = profile.value("rateHz").toDouble();
        }
        return;
    }

    if (activity.type == 5) {
        m_lastWarning = activity.text;
        return;
    }

    if (activity.type != 2)
        return;

    const QStringList details = activity.text.split(';', Qt::SkipEmptyParts);
    for (QString detail : details) {
        detail = detail.trimmed();
        if (detail.startsWith("mode ")) {
            const int arrowIndex = detail.indexOf(" -> ");
            if (arrowIndex >= 0)
                m_currentMode = detail.mid(arrowIndex + 4);
        } else if (detail.startsWith("mode=")) {
            m_currentMode = detail.mid(5);
        } else if (detail.startsWith("bitrate=")) {
            m_bitrateText = detail.mid(8);
        } else if (detail.startsWith("Fdev=")) {
            m_deviationText = detail.mid(5);
        } else if (detail.startsWith("RX BW=")) {
            m_bandwidthText = detail.mid(6);
        } else if (detail.startsWith("LoRa BW=")) {
            m_bandwidthText = detail.mid(8);
        } else if (detail.startsWith("PA=")) {
            m_powerText = detail;
        } else if (detail.startsWith("packet=") ||
                   detail.startsWith("payload-length=") ||
                   detail.startsWith("data-mode=") ||
                   detail.startsWith("LoRa SF=")) {
            m_packetText = detail;
        }
    }
}

void BlackSheepAnalysisModel::refresh()
{
    if (!m_session && !m_sessionID.isEmpty())
        m_session = DataService::getInstance()->getSession(m_sessionID);

    QVector<BlackSheepFrequencyEvent> events;
    QVector<BlackSheepActivityEvent> activities;
    resetStatistics();

    if (m_session) {
        const QHash<QString, DecodeController*> decoders = m_session->getDecodeList();
        for (DecodeController *decode : decoders) {
            if (!decode)
                continue;
            QMutexLocker listLocker(&decode->m_rowListMutex);
            for (auto iterator = decode->m_rowList.constBegin();
                 iterator != decode->m_rowList.constEnd(); ++iterator) {
                if (!iterator.key().contains("SX1272", Qt::CaseInsensitive))
                    continue;
                m_active = true;
                DecodeRowRoot *root = iterator.value();
                if (!root)
                    continue;
                QMutexLocker rowLocker(&root->mutex);
                for (const DecodeRow &row : root->row) {
                    for (const DecodeRowData &data : row.data)
                        processAnnotation(data, decode->m_multiply, events, activities);
                    for (const DecodeRowData &data : row.tmpData)
                        processAnnotation(data, decode->m_multiply, events, activities);
                }
            }
        }
    }

    std::sort(events.begin(), events.end(),
              [](const BlackSheepFrequencyEvent &left,
                 const BlackSheepFrequencyEvent &right) {
        if (left.startNs == right.startNs)
            return left.frequencyHz < right.frequencyHz;
        return left.startNs < right.startNs;
    });

    QVector<BlackSheepFrequencyEvent> uniqueEvents;
    uniqueEvents.reserve(events.count());
    for (const BlackSheepFrequencyEvent &event : events) {
        if (!uniqueEvents.isEmpty() &&
                uniqueEvents.last().startNs == event.startNs &&
                uniqueEvents.last().frequencyHz == event.frequencyHz)
            continue;
        uniqueEvents.append(event);
    }

    std::sort(activities.begin(), activities.end(),
              [](const BlackSheepActivityEvent &left,
                 const BlackSheepActivityEvent &right) {
        if (left.startNs == right.startNs) {
            if (left.type == right.type)
                return left.text < right.text;
            const int leftPriority = left.type == 6 ? -1 : left.type;
            const int rightPriority = right.type == 6 ? -1 : right.type;
            return leftPriority < rightPriority;
        }
        return left.startNs < right.startNs;
    });

    QVector<BlackSheepActivityEvent> uniqueActivities;
    uniqueActivities.reserve(activities.count());
    for (const BlackSheepActivityEvent &activity : activities) {
        if (!uniqueActivities.isEmpty()) {
            const BlackSheepActivityEvent &last = uniqueActivities.last();
            if (last.startNs == activity.startNs && last.type == activity.type &&
                    last.text == activity.text)
                continue;
        }
        uniqueActivities.append(activity);
    }

    QHash<QString, QString> keyToProfile;
    QHash<QString, QVariantMap> profileMetadata;
    QString activeProfile = "unknown";
    QString activeProfileKey;
    for (BlackSheepActivityEvent &activity : uniqueActivities) {
        if (activity.type == 6) {
            const QVariantMap profile = parseProfileAnnotation(activity.text);
            if (!profile.isEmpty()) {
                activeProfile = profile.value("rangeProfile").toString();
                activeProfileKey = profile.value("profileKey").toString();
                if (activeProfile != "unknown" && !activeProfileKey.isEmpty())
                    keyToProfile[activeProfileKey] = activeProfile;
                profileMetadata[activeProfile] = profile;
            }
        }
        activity.rangeProfile = activeProfile;
        activity.profileKey = activeProfileKey;
        updateRadioState(activity);
    }

    for (BlackSheepActivityEvent &activity : uniqueActivities) {
        if (activity.rangeProfile == "unknown" && keyToProfile.contains(activity.profileKey))
            activity.rangeProfile = keyToProfile.value(activity.profileKey);
    }
    for (BlackSheepFrequencyEvent &event : uniqueEvents) {
        if (event.rangeProfile == "unknown" && keyToProfile.contains(event.profileKey))
            event.rangeProfile = keyToProfile.value(event.profileKey);
    }

    const int firstActivity = qMax(0, uniqueActivities.count() - 80);
    for (int index = uniqueActivities.count() - 1; index >= firstActivity; --index) {
        const BlackSheepActivityEvent &activity = uniqueActivities[index];
        QVariantMap item;
        item["timeText"] = nsToShowStr(static_cast<double>(activity.startNs));
        item["kind"] = activity.kind;
        item["text"] = activity.text;
        item["warning"] = activity.type == 5;
        item["rangeProfile"] = activity.rangeProfile;
        item["profileKey"] = activity.profileKey;
        m_recentOperations.append(item);
    }

    QSet<int> channels;
    qint64 intervalSumNs = 0;
    int intervalCount = 0;
    for (int index = 0; index < uniqueEvents.count(); ++index) {
        BlackSheepFrequencyEvent &event = uniqueEvents[index];
        event.sequence = index;
        if (event.channel >= 0)
            channels.insert(event.channel);
        const double mhz = event.frequencyHz / 1000000.0;
        if (index == 0 || mhz < m_minFrequencyMhz)
            m_minFrequencyMhz = mhz;
        if (index == 0 || mhz > m_maxFrequencyMhz)
            m_maxFrequencyMhz = mhz;
        if (index > 0 && event.startNs > uniqueEvents[index - 1].startNs) {
            intervalSumNs += event.startNs - uniqueEvents[index - 1].startNs;
            ++intervalCount;
        }
    }
    m_uniqueChannelCount = channels.count();
    if (intervalCount)
        m_averageHopIntervalMs = intervalSumNs / static_cast<double>(intervalCount) / 1000000.0;

    QHash<QString, int> profileEventCounts;
    QHash<QString, QSet<int>> profileChannels;
    QHash<QString, double> profileMinFrequency;
    QHash<QString, double> profileMaxFrequency;
    QHash<QString, qint64> profileIntervalSums;
    QHash<QString, int> profileIntervalCounts;
    QHash<QString, qint64> profilePreviousStart;
    for (const BlackSheepFrequencyEvent &event : uniqueEvents) {
        const QString profile = event.rangeProfile.isEmpty() ? "unknown" : event.rangeProfile;
        const double mhz = event.frequencyHz / 1000000.0;
        const int count = profileEventCounts.value(profile);
        profileEventCounts[profile] = count + 1;
        if (event.channel >= 0)
            profileChannels[profile].insert(event.channel);
        if (count == 0 || mhz < profileMinFrequency.value(profile))
            profileMinFrequency[profile] = mhz;
        if (count == 0 || mhz > profileMaxFrequency.value(profile))
            profileMaxFrequency[profile] = mhz;
        const qint64 previous = profilePreviousStart.value(profile, -1);
        if (previous >= 0 && event.startNs > previous) {
            profileIntervalSums[profile] += event.startNs - previous;
            profileIntervalCounts[profile] += 1;
        }
        profilePreviousStart[profile] = event.startNs;
    }

    const QStringList profileOrder = {"far", "medium", "near", "unknown"};
    for (const QString &profile : profileOrder) {
        if (!profileEventCounts.contains(profile) && !profileMetadata.contains(profile) &&
                profile != m_currentRangeMode)
            continue;
        QVariantMap item;
        const QVariantMap metadata = profileMetadata.value(profile);
        item["id"] = profile;
        item["label"] = profileDisplayName(profile);
        item["eventCount"] = profileEventCounts.value(profile);
        item["uniqueChannelCount"] = profileChannels.value(profile).count();
        item["minFrequencyMhz"] = profileMinFrequency.value(profile);
        item["maxFrequencyMhz"] = profileMaxFrequency.value(profile);
        item["averageHopIntervalMs"] = profileIntervalCounts.value(profile) > 0
                ? profileIntervalSums.value(profile) /
                  static_cast<double>(profileIntervalCounts.value(profile)) / 1000000.0
                : 0.0;
        item["rateHz"] = metadata.value("rateHz", 0.0);
        item["periodMs"] = metadata.value("periodMs", 0.0);
        item["profileKey"] = metadata.value("profileKey");
        item["config"] = metadata.value("config");
        item["current"] = profile == m_currentRangeMode;
        m_rangeProfiles.append(item);
    }

    beginResetModel();
    m_events = uniqueEvents;
    m_allActivities = uniqueActivities;
    endResetModel();
    emit summaryChanged();
}

void BlackSheepAnalysisModel::clear()
{
    beginResetModel();
    m_events.clear();
    m_allActivities.clear();
    endResetModel();
    resetStatistics();
    emit summaryChanged();
}

int BlackSheepAnalysisModel::rowCount(const QModelIndex &parent) const
{
    return parent.isValid() ? 0 : m_events.count();
}

QHash<int, QByteArray> BlackSheepAnalysisModel::roleNames() const
{
    QHash<int, QByteArray> roles;
    roles[SequenceRole] = "sequence";
    roles[ChannelRole] = "channel";
    roles[ChannelTextRole] = "channelText";
    roles[StartNsRole] = "startNs";
    roles[TimeTextRole] = "timeText";
    roles[FrequencyHzRole] = "frequencyHz";
    roles[FrequencyMhzRole] = "frequencyMhz";
    roles[FrequencyTextRole] = "frequencyText";
    roles[FrfRole] = "frf";
    roles[ModeRole] = "mode";
    roles[RangeProfileRole] = "rangeProfile";
    roles[ProfileKeyRole] = "profileKey";
    return roles;
}

QVariant BlackSheepAnalysisModel::data(const QModelIndex &index, int role) const
{
    if (!index.isValid() || index.row() < 0 || index.row() >= m_events.count())
        return QVariant();
    const BlackSheepFrequencyEvent &event = m_events[index.row()];
    switch (role) {
    case Qt::DisplayRole:
    case ChannelTextRole:
        return event.channel >= 0 ? QString("CH%1").arg(event.channel, 3, 10, QChar('0')) : "CH?";
    case SequenceRole:
        return event.sequence;
    case ChannelRole:
        return event.channel;
    case StartNsRole:
        return event.startNs;
    case TimeTextRole:
        return nsToShowStr(static_cast<double>(event.startNs));
    case FrequencyHzRole:
        return event.frequencyHz;
    case FrequencyMhzRole:
        return event.frequencyHz / 1000000.0;
    case FrequencyTextRole:
        return QString::number(event.frequencyHz / 1000000.0, 'f', 6) + " MHz";
    case FrfRole:
        return "0x" + event.frf;
    case ModeRole:
        return event.mode;
    case RangeProfileRole:
        return event.rangeProfile;
    case ProfileKeyRole:
        return event.profileKey;
    default:
        return QVariant();
    }
}

QVariantMap BlackSheepAnalysisModel::get(int rowIndex) const
{
    QVariantMap result;
    if (rowIndex < 0 || rowIndex >= m_events.count())
        return result;
    const QModelIndex modelIndex = index(rowIndex, 0);
    const QHash<int, QByteArray> roles = roleNames();
    for (auto iterator = roles.constBegin(); iterator != roles.constEnd(); ++iterator)
        result[QString::fromLatin1(iterator.value())] = data(modelIndex, iterator.key());
    return result;
}

QString BlackSheepAnalysisModel::sequenceText(int maxItems) const
{
    if (m_events.isEmpty() || maxItems <= 0)
        return QString();
    const int first = qMax(0, m_events.count() - maxItems);
    QStringList channels;
    if (first > 0)
        channels.append("...");
    for (int index = first; index < m_events.count(); ++index) {
        const int channel = m_events[index].channel;
        channels.append(channel >= 0 ? QString("CH%1").arg(channel, 3, 10, QChar('0')) : "CH?");
    }
    return channels.join(" > ");
}

QVariantList BlackSheepAnalysisModel::recentHops(const QString &rangeProfile, int maxItems) const
{
    QVariantList result;
    if (maxItems <= 0)
        return result;

    QVector<int> matchingIndexes;
    matchingIndexes.reserve(m_events.count());
    for (int index = 0; index < m_events.count(); ++index) {
        const QString profile = m_events[index].rangeProfile.isEmpty()
                ? "unknown" : m_events[index].rangeProfile;
        if (rangeProfile == "all" || rangeProfile.isEmpty() || profile == rangeProfile)
            matchingIndexes.append(index);
    }

    const int first = qMax(0, matchingIndexes.count() - maxItems);
    for (int position = matchingIndexes.count() - 1; position >= first; --position) {
        QVariantMap item = get(matchingIndexes[position]);
        item["profileSequence"] = position;
        result.append(item);
    }
    return result;
}

bool BlackSheepAnalysisModel::exportDetailedLog(const QUrl &fileUrl, const QString &format)
{
    refresh();
    m_lastExportError.clear();

    const QString path = fileUrl.isLocalFile() ? fileUrl.toLocalFile() : fileUrl.toString();
    if (path.isEmpty()) {
        m_lastExportError = tr("Export path is empty.");
        emit exportStateChanged();
        return false;
    }
    if (m_allActivities.isEmpty()) {
        m_lastExportError = tr("No SX1272 decoded events are available.");
        emit exportStateChanged();
        return false;
    }

    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        m_lastExportError = file.errorString();
        emit exportStateChanged();
        return false;
    }

    const QString normalizedFormat = format.trimmed().toLower();
    if (normalizedFormat == "json") {
        QJsonObject root;
        QJsonObject metadata;
        metadata["format"] = "atk-logic-blacksheep-sx1272";
        metadata["format_version"] = 2;
        metadata["created_at"] = QDateTime::currentDateTime().toString(Qt::ISODateWithMs);
        metadata["decoder"] = "BlackSheep SX1272/SX1273";
        metadata["frequency_formula"] = "frequency_hz = FRF * FXOSC / 2^19";
        metadata["intended_use"] = "RC/TLM hopping and radio-state analysis";
        QJsonObject profileDefinitions;
        profileDefinitions["far"] = "Long/ultra-long range, nominal 4 Hz";
        profileDefinitions["medium"] = "Medium/normal long range, nominal 50 Hz";
        profileDefinitions["near"] = "Near/high-speed range, nominal 150 Hz";
        profileDefinitions["unknown"] = "Configuration fingerprint observed but timing not yet classified";
        metadata["range_profile_definitions"] = profileDefinitions;
        root["metadata"] = metadata;

        QJsonObject summary;
        summary["register_reads"] = m_readCount;
        summary["register_writes"] = m_writeCount;
        summary["tx_fifo_packets"] = m_txPacketCount;
        summary["tx_fifo_bytes"] = m_txByteCount;
        summary["rx_fifo_packets"] = m_rxPacketCount;
        summary["rx_fifo_bytes"] = m_rxByteCount;
        summary["mode_transitions"] = m_modeTransitionCount;
        summary["warnings"] = m_warningCount;
        summary["frequency_events"] = m_events.count();
        summary["unique_channels"] = m_uniqueChannelCount;
        summary["min_frequency_mhz"] = m_minFrequencyMhz;
        summary["max_frequency_mhz"] = m_maxFrequencyMhz;
        summary["average_hop_interval_ms"] = m_averageHopIntervalMs;
        summary["current_range_profile"] = m_currentRangeMode;
        summary["current_update_rate_hz"] = m_currentUpdateRateHz;
        summary["range_profile_count"] = m_rangeProfiles.count();
        root["summary"] = summary;
        root["range_profiles"] = QJsonArray::fromVariantList(m_rangeProfiles);

        QJsonObject radioState;
        radioState["mode"] = m_currentMode;
        radioState["channel"] = m_currentChannelText;
        radioState["frequency"] = m_currentFrequencyText;
        radioState["frf"] = m_currentFrf;
        radioState["bitrate"] = m_bitrateText;
        radioState["frequency_deviation"] = m_deviationText;
        radioState["bandwidth"] = m_bandwidthText;
        radioState["power_amplifier"] = m_powerText;
        radioState["packet"] = m_packetText;
        radioState["last_warning"] = m_lastWarning;
        radioState["range_profile"] = m_currentRangeMode;
        radioState["update_rate_hz"] = m_currentUpdateRateHz;
        root["final_radio_state"] = radioState;

        QJsonArray hoppingSequence;
        qint64 previousStartNs = -1;
        QHash<QString, qint64> previousProfileStartNs;
        QHash<QString, int> profileSequences;
        for (const BlackSheepFrequencyEvent &event : m_events) {
            QJsonObject item;
            item["sequence"] = event.sequence;
            item["start_ns"] = static_cast<double>(event.startNs);
            item["time"] = nsToShowStr(static_cast<double>(event.startNs));
            if (event.channel < 0)
                item["channel"] = QJsonValue::Null;
            else
                item["channel"] = event.channel;
            item["frequency_hz"] = static_cast<double>(event.frequencyHz);
            item["frequency_mhz"] = event.frequencyHz / 1000000.0;
            item["frf"] = "0x" + event.frf;
            item["mode"] = event.mode;
            const QString profile = event.rangeProfile.isEmpty() ? "unknown" : event.rangeProfile;
            const int profileSequence = profileSequences.value(profile);
            item["range_profile"] = profile;
            item["profile_key"] = event.profileKey;
            item["profile_sequence"] = profileSequence;
            profileSequences[profile] = profileSequence + 1;
            if (previousStartNs >= 0) {
                const qint64 deltaNs = event.startNs - previousStartNs;
                item["delta_ns"] = static_cast<double>(deltaNs);
                item["delta_us"] = deltaNs / 1000.0;
                item["delta_ms"] = deltaNs / 1000000.0;
            }
            previousStartNs = event.startNs;
            const qint64 previousProfileStart = previousProfileStartNs.value(profile, -1);
            if (previousProfileStart >= 0) {
                const qint64 profileDeltaNs = event.startNs - previousProfileStart;
                item["profile_delta_ns"] = static_cast<double>(profileDeltaNs);
                item["profile_delta_us"] = profileDeltaNs / 1000.0;
                item["profile_delta_ms"] = profileDeltaNs / 1000000.0;
            }
            previousProfileStartNs[profile] = event.startNs;
            hoppingSequence.append(item);
        }
        root["hopping_sequence"] = hoppingSequence;

        QJsonArray events;
        for (int index = 0; index < m_allActivities.count(); ++index) {
            const BlackSheepActivityEvent &activity = m_allActivities[index];
            QJsonObject item;
            item["sequence"] = index;
            item["start_ns"] = static_cast<double>(activity.startNs);
            item["time"] = nsToShowStr(static_cast<double>(activity.startNs));
            item["type"] = activity.kind;
            item["text"] = activity.text;
            item["range_profile"] = activity.rangeProfile.isEmpty() ? "unknown" : activity.rangeProfile;
            item["profile_key"] = activity.profileKey;
            const QJsonObject parsed = parseActivity(activity);
            if (!parsed.isEmpty())
                item["parsed"] = parsed;
            events.append(item);
        }
        root["events"] = events;

        if (file.write(QJsonDocument(root).toJson(QJsonDocument::Indented)) < 0) {
            m_lastExportError = file.errorString();
            file.cancelWriting();
            emit exportStateChanged();
            return false;
        }
    } else if (normalizedFormat == "csv") {
        QTextStream stream(&file);
        QTextCodec *codec = QTextCodec::codecForName("GB18030");
        if (codec)
            stream.setCodec(codec);
        stream << "event_index,start_ns,time,event_type,operation,address,registers_json,details_json,"
                  "hop_sequence,hop_delta_us,range_profile,profile_key,profile_hop_sequence,"
                  "profile_hop_delta_us,channel,frequency_hz,frequency_mhz,frf,mode,"
                  "direction,byte_count,payload_hex,warning,raw_text\r\n";
        int hopSequence = -1;
        qint64 previousHopStartNs = -1;
        QHash<QString, int> profileHopSequences;
        QHash<QString, qint64> previousProfileHopStartNs;
        for (int index = 0; index < m_allActivities.count(); ++index) {
            const BlackSheepActivityEvent &activity = m_allActivities[index];
            const QJsonObject parsed = parseActivity(activity);
            QString hopSequenceText;
            QString hopDeltaUsText;
            QString profileHopSequenceText;
            QString profileHopDeltaUsText;
            const QString profile = activity.rangeProfile.isEmpty() ? "unknown" : activity.rangeProfile;
            if (activity.type == 3 && parsed.contains("frequency_hz")) {
                ++hopSequence;
                hopSequenceText = QString::number(hopSequence);
                if (previousHopStartNs >= 0)
                    hopDeltaUsText = QString::number((activity.startNs - previousHopStartNs) / 1000.0, 'f', 3);
                previousHopStartNs = activity.startNs;
                const int profileSequence = profileHopSequences.value(profile);
                profileHopSequenceText = QString::number(profileSequence);
                profileHopSequences[profile] = profileSequence + 1;
                const qint64 previousProfileStart = previousProfileHopStartNs.value(profile, -1);
                if (previousProfileStart >= 0)
                    profileHopDeltaUsText = QString::number(
                                (activity.startNs - previousProfileStart) / 1000.0, 'f', 3);
                previousProfileHopStartNs[profile] = activity.startNs;
            }
            QStringList columns;
            columns << QString::number(index)
                    << QString::number(activity.startNs)
                    << nsToShowStr(static_cast<double>(activity.startNs))
                    << activity.kind
                    << parsed.value("operation").toString()
                    << parsed.value("address").toString()
                    << jsonCompact(parsed.value("registers"))
                    << jsonCompact(parsed.value("details"))
                    << hopSequenceText
                    << hopDeltaUsText
                    << profile
                    << activity.profileKey
                    << profileHopSequenceText
                    << profileHopDeltaUsText;
            if (!parsed.contains("channel") || parsed.value("channel").isNull())
                columns << QString();
            else
                columns << QString::number(parsed.value("channel").toInt());
            columns << (parsed.contains("frequency_hz") ? QString::number(parsed.value("frequency_hz").toDouble(), 'f', 0) : QString())
                    << (parsed.contains("frequency_mhz") ? QString::number(parsed.value("frequency_mhz").toDouble(), 'f', 6) : QString())
                    << parsed.value("frf").toString()
                    << parsed.value("mode").toString()
                    << parsed.value("direction").toString()
                    << (parsed.contains("byte_count") ? QString::number(parsed.value("byte_count").toInt()) : QString())
                    << parsed.value("payload_hex").toString()
                    << parsed.value("warning").toString()
                    << activity.text;
            for (int column = 0; column < columns.count(); ++column) {
                if (column)
                    stream << ',';
                stream << csvEscape(columns[column]);
            }
            stream << "\r\n";
        }
        stream.flush();
        if (stream.status() != QTextStream::Ok) {
            m_lastExportError = file.errorString();
            file.cancelWriting();
            emit exportStateChanged();
            return false;
        }
    } else {
        m_lastExportError = tr("Unsupported export format: %1").arg(format);
        file.cancelWriting();
        emit exportStateChanged();
        return false;
    }

    if (!file.commit()) {
        m_lastExportError = file.errorString();
        emit exportStateChanged();
        return false;
    }

    emit exportStateChanged();
    return true;
}

int BlackSheepAnalysisModel::count() const { return m_events.count(); }
bool BlackSheepAnalysisModel::active() const { return m_active; }
int BlackSheepAnalysisModel::readCount() const { return m_readCount; }
int BlackSheepAnalysisModel::writeCount() const { return m_writeCount; }
int BlackSheepAnalysisModel::txPacketCount() const { return m_txPacketCount; }
int BlackSheepAnalysisModel::rxPacketCount() const { return m_rxPacketCount; }
int BlackSheepAnalysisModel::txByteCount() const { return m_txByteCount; }
int BlackSheepAnalysisModel::rxByteCount() const { return m_rxByteCount; }
int BlackSheepAnalysisModel::modeTransitionCount() const { return m_modeTransitionCount; }
int BlackSheepAnalysisModel::uniqueChannelCount() const { return m_uniqueChannelCount; }
double BlackSheepAnalysisModel::minFrequencyMhz() const { return m_minFrequencyMhz; }
double BlackSheepAnalysisModel::maxFrequencyMhz() const { return m_maxFrequencyMhz; }
double BlackSheepAnalysisModel::averageHopIntervalMs() const { return m_averageHopIntervalMs; }
QString BlackSheepAnalysisModel::currentMode() const { return m_currentMode; }
QString BlackSheepAnalysisModel::currentChannelText() const { return m_currentChannelText; }
QString BlackSheepAnalysisModel::currentFrequencyText() const { return m_currentFrequencyText; }
QString BlackSheepAnalysisModel::currentFrf() const { return m_currentFrf; }
QString BlackSheepAnalysisModel::bitrateText() const { return m_bitrateText; }
QString BlackSheepAnalysisModel::deviationText() const { return m_deviationText; }
QString BlackSheepAnalysisModel::bandwidthText() const { return m_bandwidthText; }
QString BlackSheepAnalysisModel::powerText() const { return m_powerText; }
QString BlackSheepAnalysisModel::packetText() const { return m_packetText; }
QString BlackSheepAnalysisModel::lastWarning() const { return m_lastWarning; }
int BlackSheepAnalysisModel::warningCount() const { return m_warningCount; }
QVariantList BlackSheepAnalysisModel::recentOperations() const { return m_recentOperations; }
QString BlackSheepAnalysisModel::currentRangeMode() const { return m_currentRangeMode; }
double BlackSheepAnalysisModel::currentUpdateRateHz() const { return m_currentUpdateRateHz; }
int BlackSheepAnalysisModel::rangeProfileCount() const { return m_rangeProfiles.count(); }
QVariantList BlackSheepAnalysisModel::rangeProfiles() const { return m_rangeProfiles; }
QString BlackSheepAnalysisModel::lastExportError() const { return m_lastExportError; }
