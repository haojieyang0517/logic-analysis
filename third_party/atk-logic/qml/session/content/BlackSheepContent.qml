import QtQuick 2.15
import QtQuick.Controls 2.5
import Qt.labs.platform 1.1 as Platform
import "../../config"
import "../../style"

Rectangle {
    id: root
    property var analysisModel: blackSheepAnalysisModel
    property int modelRevision: 0
    property string exportMessage: ""
    property bool exportFailed: false
    property string selectedRangeProfile: "current"

    function rangeProfileFilter() {
        if (selectedRangeProfile !== "current")
            return selectedRangeProfile
        return analysisModel && analysisModel.currentRangeMode ? analysisModel.currentRangeMode : "unknown"
    }

    function rangeLabel(profile) {
        if (profile === "far")
            return qsTr("远距")
        if (profile === "medium")
            return qsTr("中距")
        if (profile === "near")
            return qsTr("近距")
        if (profile === "all")
            return qsTr("全部")
        if (profile === "current")
            return qsTr("当前")
        return qsTr("未知")
    }

    color: Config.background2Color

    Timer {
        interval: 300
        repeat: true
        running: root.visible
        triggeredOnStart: true
        onTriggered: {
            if (root.analysisModel)
                root.analysisModel.refresh()
        }
    }

    Connections {
        target: root.analysisModel
        function onSummaryChanged() { ++root.modelRevision }
    }

    Platform.FileDialog {
        id: exportDialog
        property string exportFormat: "json"
        title: qsTr("导出黑羊 SX1272 详细日志")
        folder: Platform.StandardPaths.standardLocations(Platform.StandardPaths.DesktopLocation)[0]
        fileMode: Platform.FileDialog.SaveFile
        nameFilters: exportFormat === "json" ? ["JSON file (*.json)"] : ["CSV file (*.csv)"]
        defaultSuffix: exportFormat
        onAccepted: {
            var ok = root.analysisModel && root.analysisModel.exportDetailedLog(exportDialog.file, exportFormat)
            root.exportFailed = !ok
            root.exportMessage = ok ? qsTr("详细日志已导出") :
                                      (root.analysisModel ? root.analysisModel.lastExportError : qsTr("导出失败"))
            exportMessageTimer.restart()
        }
    }

    Timer {
        id: exportMessageTimer
        interval: 4000
        onTriggered: root.exportMessage = ""
    }

    Flickable {
        id: scrollView
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentWidth: width
        contentHeight: contentColumn.height + 28

        ScrollBar.vertical: ScrollBar {
            policy: scrollView.contentHeight > scrollView.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
        }

        Column {
            id: contentColumn
            x: 14
            y: 14
            width: Math.max(180, scrollView.width - 28)
            spacing: 10

            Row {
                width: parent.width
                height: 38
                spacing: 9

                Image {
                    width: 28
                    height: 28
                    anchors.verticalCenter: parent.verticalCenter
                    source: root.analysisModel && root.analysisModel.active ?
                                "resource/icon/BlackSheepActivate.svg" : "resource/icon/BlackSheep.svg"
                    sourceSize.width: 28
                    sourceSize.height: 28
                }

                Column {
                    width: parent.width - 100
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Text {
                        width: parent.width
                        text: qsTr("黑羊 SX1272")
                        color: Config.textColor
                        font.pixelSize: 15
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width
                        text: qsTr("寄存器、射频参数与跳频分析")
                        color: Config.subheadColor
                        font.pixelSize: 10
                        elide: Text.ElideRight
                    }
                }

                Row {
                    width: 63
                    spacing: 5
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        width: 7
                        height: 7
                        radius: 4
                        anchors.verticalCenter: parent.verticalCenter
                        color: root.analysisModel && root.analysisModel.active ? Config.green : Config.subheadColor
                    }
                    Text {
                        width: 51
                        text: root.analysisModel && root.analysisModel.active ? qsTr("解析中") : qsTr("无数据")
                        color: root.analysisModel && root.analysisModel.active ? Config.green : Config.subheadColor
                        font.pixelSize: 10
                        elide: Text.ElideRight
                    }
                }
            }

            Rectangle {
                width: parent.width
                height: 1
                color: Config.lineColor
            }

            Item {
                width: parent.width
                height: 82

                Text {
                    width: parent.width
                    text: root.analysisModel ? root.analysisModel.currentFrequencyText : "--"
                    color: root.analysisModel && root.analysisModel.count > 0 ? Config.textColor : Config.subheadColor
                    font.pixelSize: 22
                    font.bold: true
                    elide: Text.ElideRight
                }
                Text {
                    anchors.top: parent.top
                    anchors.topMargin: 33
                    width: parent.width
                    text: root.analysisModel ?
                              root.analysisModel.currentChannelText + "   " + root.analysisModel.currentMode : "--"
                    color: Config.iceBlue
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }
                Text {
                    anchors.top: parent.top
                    anchors.topMargin: 54
                    width: parent.width
                    text: {
                        var profile = root.analysisModel ? root.analysisModel.currentRangeMode : "unknown"
                        var rate = root.analysisModel ? root.analysisModel.currentUpdateRateHz : 0
                        return qsTr("距离模式：") + root.rangeLabel(profile) +
                               (rate > 0 ? "   " + rate.toFixed(3) + " Hz" : "")
                    }
                    color: root.analysisModel && root.analysisModel.currentRangeMode !== "unknown" ?
                               Config.green : Config.subheadColor
                    font.pixelSize: 11
                    font.bold: true
                    elide: Text.ElideRight
                }
            }

            Grid {
                width: parent.width
                columns: 2
                columnSpacing: 6
                rowSpacing: 6

                Repeater {
                    model: [
                        {"label": qsTr("SPI 读/写"), "value": root.analysisModel ? root.analysisModel.readCount + " / " + root.analysisModel.writeCount : "0 / 0"},
                        {"label": qsTr("切频/频道"), "value": root.analysisModel ? root.analysisModel.count + " / " + root.analysisModel.uniqueChannelCount : "0 / 0"},
                        {"label": qsTr("TX 包/字节"), "value": root.analysisModel ? root.analysisModel.txPacketCount + " / " + root.analysisModel.txByteCount : "0 / 0"},
                        {"label": qsTr("RX 包/字节"), "value": root.analysisModel ? root.analysisModel.rxPacketCount + " / " + root.analysisModel.rxByteCount : "0 / 0"},
                        {"label": qsTr("模式切换"), "value": root.analysisModel ? root.analysisModel.modeTransitionCount : 0},
                        {"label": qsTr("告警"), "value": root.analysisModel ? root.analysisModel.warningCount : 0}
                    ]
                    Rectangle {
                        width: (contentColumn.width - 6) / 2
                        height: 50
                        color: Config.backgroundColor
                        border.width: 1
                        border.color: Config.lineColor
                        radius: 3
                        Text {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 7
                            text: modelData.label
                            color: Config.subheadColor
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            anchors.margins: 7
                            text: modelData.value
                            color: Config.textColor
                            font.pixelSize: 13
                            font.bold: true
                            elide: Text.ElideRight
                        }
                    }
                }
            }

            Row {
                width: parent.width
                height: 30
                spacing: 6

                TextButton {
                    width: (parent.width - 6) / 2
                    height: parent.height
                    text: qsTr("导出 JSON")
                    enabled: root.analysisModel && root.analysisModel.active
                    textColor: "white"
                    textEnterColor: "white"
                    backgroundColor: Config.mouseCheckColor
                    backgroundEnterColor: "#4b96ff"
                    backgroundPressedColor: "#2774df"
                    onClicked: {
                        exportDialog.exportFormat = "json"
                        exportDialog.open()
                    }
                }

                TextButton {
                    width: (parent.width - 6) / 2
                    height: parent.height
                    text: qsTr("导出 CSV")
                    enabled: root.analysisModel && root.analysisModel.active
                    backgroundColor: Config.backgroundColor
                    backgroundEnterColor: Config.mouseEnterColor
                    backgroundPressedColor: Config.mouseEnterColor
                    backgroundRectangle.border.width: 1
                    backgroundRectangle.border.color: enabled ? Config.lineColor : Config.lineDisableColor
                    onClicked: {
                        exportDialog.exportFormat = "csv"
                        exportDialog.open()
                    }
                }
            }

            Text {
                visible: root.exportMessage !== ""
                width: parent.width
                height: visible ? 20 : 0
                text: root.exportMessage
                color: root.exportFailed ? Config.red : Config.green
                font.pixelSize: 10
                elide: Text.ElideMiddle
                horizontalAlignment: Text.AlignHCenter
            }

            Text {
                width: parent.width
                topPadding: 4
                text: qsTr("无线状态")
                color: Config.textColor
                font.pixelSize: 13
                font.bold: true
            }

            Column {
                width: parent.width
                Repeater {
                    model: [
                        {"label": qsTr("模式"), "value": root.analysisModel ? root.analysisModel.currentMode : "--"},
                        {"label": qsTr("FRF"), "value": root.analysisModel ? root.analysisModel.currentFrf : "--"},
                        {"label": qsTr("比特率"), "value": root.analysisModel ? root.analysisModel.bitrateText : "--"},
                        {"label": qsTr("频偏"), "value": root.analysisModel ? root.analysisModel.deviationText : "--"},
                        {"label": qsTr("带宽"), "value": root.analysisModel ? root.analysisModel.bandwidthText : "--"},
                        {"label": qsTr("功放"), "value": root.analysisModel ? root.analysisModel.powerText : "--"},
                        {"label": qsTr("数据包"), "value": root.analysisModel ? root.analysisModel.packetText : "--"}
                    ]
                    Item {
                        width: contentColumn.width
                        height: 29
                        Text {
                            width: 64
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.label
                            color: Config.subheadColor
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 70
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.value
                            color: Config.textColor
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            height: 1
                            color: Config.lineColor
                        }
                    }
                }
            }

            Text {
                visible: root.analysisModel && root.analysisModel.warningCount > 0
                width: parent.width
                height: visible ? implicitHeight : 0
                text: qsTr("最近告警：") + (root.analysisModel ? root.analysisModel.lastWarning : "")
                color: Config.red
                font.pixelSize: 10
                wrapMode: Text.Wrap
            }

            Row {
                width: parent.width
                height: 26
                spacing: 4

                Repeater {
                    model: ["current", "far", "medium", "near", "all"]
                    TextButton {
                        width: (contentColumn.width - 16) / 5
                        height: 26
                        text: root.rangeLabel(modelData)
                        textFontSize: 10
                        textColor: root.selectedRangeProfile === modelData ? "white" : Config.textColor
                        textEnterColor: "white"
                        backgroundColor: root.selectedRangeProfile === modelData ?
                                             Config.mouseCheckColor : Config.backgroundColor
                        backgroundEnterColor: Config.mouseCheckColor
                        backgroundPressedColor: Config.mouseCheckColor
                        backgroundRectangle.border.width: 1
                        backgroundRectangle.border.color: root.selectedRangeProfile === modelData ?
                                                              Config.mouseCheckColor : Config.lineColor
                        onClicked: root.selectedRangeProfile = modelData
                    }
                }
            }

            BlackSheepFrequencyView {
                width: parent.width
                analysisModel: root.analysisModel
                profileFilter: root.rangeProfileFilter()
            }

            Text {
                visible: !root.analysisModel || root.analysisModel.count === 0
                width: parent.width
                height: visible ? 40 : 0
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignHCenter
                text: qsTr("未检测到 SX1272 频率事件")
                color: Config.subheadColor
                font.pixelSize: 11
            }

            TextButton {
                visible: !root.analysisModel || !root.analysisModel.active
                width: parent.width
                height: visible ? 30 : 0
                text: qsTr("配置 SX1272 解码")
                textColor: Config.iceBlue
                textEnterColor: "white"
                backgroundColor: Config.backgroundColor
                backgroundEnterColor: Config.mouseCheckColor
                backgroundPressedColor: Config.mouseCheckColor
                backgroundRectangle.border.width: 1
                backgroundRectangle.border.color: Config.iceBlue
                onClicked: {
                    sSignal.setSidebarContentType(Config.SidebarContentType.Decode)
                    sSignal.showBlackSheepDecoder()
                }
            }

            Text {
                visible: root.analysisModel && root.analysisModel.count > 0
                width: parent.width
                height: visible ? 22 : 0
                text: qsTr("最近切频")
                color: Config.textColor
                font.pixelSize: 13
                font.bold: true
            }

            Column {
                visible: root.analysisModel && root.analysisModel.count > 0
                width: parent.width
                height: visible ? implicitHeight : 0

                Repeater {
                    model: {
                        root.modelRevision
                        return root.analysisModel ? root.analysisModel.recentHops(root.rangeProfileFilter(), 12) : []
                    }
                    Item {
                        property var hop: modelData
                        width: contentColumn.width
                        height: 34
                        Text {
                            width: 64
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: hop.timeText || ""
                            color: Config.subheadColor
                            font.pixelSize: 9
                            elide: Text.ElideRight
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 70
                            width: 45
                            anchors.verticalCenter: parent.verticalCenter
                            text: hop.channelText || ""
                            color: Config.iceBlue
                            font.pixelSize: 10
                            font.bold: true
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 119
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: (hop.frequencyText || "") + "  " + (hop.mode || "")
                            color: Config.textColor
                            font.pixelSize: 9
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            height: 1
                            color: Config.lineColor
                        }
                    }
                }
            }

            Text {
                visible: root.analysisModel && root.analysisModel.recentOperations.length > 0
                width: parent.width
                height: visible ? 22 : 0
                topPadding: 4
                text: qsTr("最近寄存器与 FIFO 活动")
                color: Config.textColor
                font.pixelSize: 13
                font.bold: true
            }

            Column {
                visible: root.analysisModel && root.analysisModel.recentOperations.length > 0
                width: parent.width
                height: visible ? implicitHeight : 0

                Repeater {
                    model: root.analysisModel ? root.analysisModel.recentOperations : []
                    Item {
                        width: contentColumn.width
                        height: 43
                        Row {
                            width: parent.width
                            height: 17
                            spacing: 7
                            Text {
                                width: 68
                                text: modelData.timeText
                                color: Config.subheadColor
                                font.pixelSize: 9
                                elide: Text.ElideRight
                            }
                            Text {
                                width: parent.width - 75
                                text: modelData.kind + " · " + root.rangeLabel(modelData.rangeProfile)
                                color: modelData.warning ? Config.red : Config.iceBlue
                                font.pixelSize: 9
                                font.bold: true
                                elide: Text.ElideRight
                            }
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.topMargin: 17
                            height: 20
                            text: modelData.text
                            color: modelData.warning ? Config.red : Config.textColor
                            font.pixelSize: 9
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                        }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            height: 1
                            color: Config.lineColor
                        }
                    }
                }
            }
        }
    }
}
