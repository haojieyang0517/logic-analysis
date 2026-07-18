#ifndef BLACKSHEEP_ANALYSIS_MODEL_H
#define BLACKSHEEP_ANALYSIS_MODEL_H

#include <QAbstractListModel>
#include <QVariantList>
#include <QVariantMap>
#include <QVector>
#include <QUrl>

class Session;
struct DecodeRowData;

struct BlackSheepFrequencyEvent
{
    qint32 sequence;
    qint32 channel;
    qint64 startNs;
    qint64 frequencyHz;
    QString frf;
    QString mode;
    QString rangeProfile;
    QString profileKey;
};

struct BlackSheepActivityEvent
{
    qint64 startNs;
    qint32 type;
    QString kind;
    QString text;
    QString rangeProfile;
    QString profileKey;
};

class BlackSheepAnalysisModel : public QAbstractListModel
{
    Q_OBJECT
    Q_PROPERTY(int count READ count NOTIFY summaryChanged)
    Q_PROPERTY(bool active READ active NOTIFY summaryChanged)
    Q_PROPERTY(int readCount READ readCount NOTIFY summaryChanged)
    Q_PROPERTY(int writeCount READ writeCount NOTIFY summaryChanged)
    Q_PROPERTY(int txPacketCount READ txPacketCount NOTIFY summaryChanged)
    Q_PROPERTY(int rxPacketCount READ rxPacketCount NOTIFY summaryChanged)
    Q_PROPERTY(int txByteCount READ txByteCount NOTIFY summaryChanged)
    Q_PROPERTY(int rxByteCount READ rxByteCount NOTIFY summaryChanged)
    Q_PROPERTY(int modeTransitionCount READ modeTransitionCount NOTIFY summaryChanged)
    Q_PROPERTY(int uniqueChannelCount READ uniqueChannelCount NOTIFY summaryChanged)
    Q_PROPERTY(double minFrequencyMhz READ minFrequencyMhz NOTIFY summaryChanged)
    Q_PROPERTY(double maxFrequencyMhz READ maxFrequencyMhz NOTIFY summaryChanged)
    Q_PROPERTY(double averageHopIntervalMs READ averageHopIntervalMs NOTIFY summaryChanged)
    Q_PROPERTY(QString currentMode READ currentMode NOTIFY summaryChanged)
    Q_PROPERTY(QString currentChannelText READ currentChannelText NOTIFY summaryChanged)
    Q_PROPERTY(QString currentFrequencyText READ currentFrequencyText NOTIFY summaryChanged)
    Q_PROPERTY(QString currentFrf READ currentFrf NOTIFY summaryChanged)
    Q_PROPERTY(QString bitrateText READ bitrateText NOTIFY summaryChanged)
    Q_PROPERTY(QString deviationText READ deviationText NOTIFY summaryChanged)
    Q_PROPERTY(QString bandwidthText READ bandwidthText NOTIFY summaryChanged)
    Q_PROPERTY(QString powerText READ powerText NOTIFY summaryChanged)
    Q_PROPERTY(QString packetText READ packetText NOTIFY summaryChanged)
    Q_PROPERTY(QString lastWarning READ lastWarning NOTIFY summaryChanged)
    Q_PROPERTY(int warningCount READ warningCount NOTIFY summaryChanged)
    Q_PROPERTY(QVariantList recentOperations READ recentOperations NOTIFY summaryChanged)
    Q_PROPERTY(QString currentRangeMode READ currentRangeMode NOTIFY summaryChanged)
    Q_PROPERTY(double currentUpdateRateHz READ currentUpdateRateHz NOTIFY summaryChanged)
    Q_PROPERTY(int rangeProfileCount READ rangeProfileCount NOTIFY summaryChanged)
    Q_PROPERTY(QVariantList rangeProfiles READ rangeProfiles NOTIFY summaryChanged)
    Q_PROPERTY(QString lastExportError READ lastExportError NOTIFY exportStateChanged)

public:
    explicit BlackSheepAnalysisModel(QObject *parent = nullptr);

    Q_INVOKABLE void init(const QString &sessionID);
    Q_INVOKABLE void refresh();
    Q_INVOKABLE void clear();
    Q_INVOKABLE QVariantMap get(int rowIndex) const;
    Q_INVOKABLE QString sequenceText(int maxItems = 12) const;
    Q_INVOKABLE QVariantList recentHops(const QString &rangeProfile = QStringLiteral("all"),
                                        int maxItems = 12) const;
    Q_INVOKABLE bool exportDetailedLog(const QUrl &fileUrl, const QString &format);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QHash<int, QByteArray> roleNames() const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;

    int count() const;
    bool active() const;
    int readCount() const;
    int writeCount() const;
    int txPacketCount() const;
    int rxPacketCount() const;
    int txByteCount() const;
    int rxByteCount() const;
    int modeTransitionCount() const;
    int uniqueChannelCount() const;
    double minFrequencyMhz() const;
    double maxFrequencyMhz() const;
    double averageHopIntervalMs() const;
    QString currentMode() const;
    QString currentChannelText() const;
    QString currentFrequencyText() const;
    QString currentFrf() const;
    QString bitrateText() const;
    QString deviationText() const;
    QString bandwidthText() const;
    QString powerText() const;
    QString packetText() const;
    QString lastWarning() const;
    int warningCount() const;
    QVariantList recentOperations() const;
    QString currentRangeMode() const;
    double currentUpdateRateHz() const;
    int rangeProfileCount() const;
    QVariantList rangeProfiles() const;
    QString lastExportError() const;

signals:
    void summaryChanged();
    void exportStateChanged();

private:
    enum ItemRole
    {
        SequenceRole = Qt::UserRole + 1,
        ChannelRole,
        ChannelTextRole,
        StartNsRole,
        TimeTextRole,
        FrequencyHzRole,
        FrequencyMhzRole,
        FrequencyTextRole,
        FrfRole,
        ModeRole,
        RangeProfileRole,
        ProfileKeyRole
    };

    void processAnnotation(const DecodeRowData &data, qint32 multiply,
                           QVector<BlackSheepFrequencyEvent> &events,
                           QVector<BlackSheepActivityEvent> &activities);
    void updateRadioState(const BlackSheepActivityEvent &activity);
    void resetStatistics();

private:
    QString m_sessionID;
    Session *m_session = nullptr;
    QVector<BlackSheepFrequencyEvent> m_events;
    QVector<BlackSheepActivityEvent> m_allActivities;
    bool m_active = false;
    int m_readCount = 0;
    int m_writeCount = 0;
    int m_txPacketCount = 0;
    int m_rxPacketCount = 0;
    int m_txByteCount = 0;
    int m_rxByteCount = 0;
    int m_modeTransitionCount = 0;
    int m_uniqueChannelCount = 0;
    double m_minFrequencyMhz = 0;
    double m_maxFrequencyMhz = 0;
    double m_averageHopIntervalMs = 0;
    QString m_currentMode;
    QString m_currentChannelText;
    QString m_currentFrequencyText;
    QString m_currentFrf;
    QString m_bitrateText;
    QString m_deviationText;
    QString m_bandwidthText;
    QString m_powerText;
    QString m_packetText;
    QString m_lastWarning;
    int m_warningCount = 0;
    QVariantList m_recentOperations;
    QString m_currentRangeMode;
    double m_currentUpdateRateHz = 0;
    QVariantList m_rangeProfiles;
    QString m_lastExportError;
};

#endif // BLACKSHEEP_ANALYSIS_MODEL_H
