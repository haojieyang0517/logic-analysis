import QtQuick 2.15
import QtQuick.Controls 2.5
import "../../config"

Rectangle {
    id: root
    property var analysisModel
    property int displayMode: 0
    property int hoverIndex: -1
    property string profileFilter: "all"

    visible: analysisModel && filteredItems().length > 0
    height: visible ? 252 : 0
    width: parent ? parent.width : 0
    color: Config.backgroundColor
    border.width: 1
    border.color: Config.lineColor
    radius: 3
    clip: true

    function refreshView() {
        frequencyCanvas.requestPaint()
        if (!analysisModel || hoverIndex >= filteredItems().length)
            hoverIndex = -1
    }

    function filteredItems() {
        var items = []
        if (!analysisModel)
            return items
        for (var index = 0; index < analysisModel.count; ++index) {
            var item = analysisModel.get(index)
            var profile = item.rangeProfile || "unknown"
            if (profileFilter === "all" || profile === profileFilter)
                items.push(item)
        }
        return items
    }

    function filteredSummary() {
        var items = filteredItems()
        var channels = {}
        var intervalSum = 0
        var intervalCount = 0
        for (var index = 0; index < items.length; ++index) {
            if (items[index].channel >= 0)
                channels[items[index].channel] = true
            if (index > 0 && items[index].startNs > items[index - 1].startNs) {
                intervalSum += items[index].startNs - items[index - 1].startNs
                ++intervalCount
            }
        }
        return {
            "count": items.length,
            "unique": Object.keys(channels).length,
            "averageMs": intervalCount ? intervalSum / intervalCount / 1000000.0 : 0
        }
    }

    function filteredSequenceText(maxItems) {
        var items = filteredItems()
        var first = Math.max(0, items.length - maxItems)
        var sequence = first > 0 ? ["..."] : []
        for (var index = first; index < items.length; ++index)
            sequence.push(items[index].channelText)
        return sequence.join(" > ")
    }

    onProfileFilterChanged: refreshView()

    Connections {
        target: analysisModel
        function onSummaryChanged() { root.refreshView() }
    }

    Column {
        anchors.fill: parent
        anchors.margins: 8
        spacing: 5

        Row {
            width: parent.width
            height: 24
            spacing: 6

            Text {
                width: parent.width - modeSwitch.width - parent.spacing
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("频道切换图")
                color: Config.textColor
                font.pixelSize: 13
                font.bold: true
                elide: Text.ElideRight
            }

            Row {
                id: modeSwitch
                width: 92
                height: 22

                Repeater {
                    model: [qsTr("频道"), qsTr("频率")]
                    Rectangle {
                        width: modeSwitch.width / 2
                        height: modeSwitch.height
                        color: root.displayMode === index ? Config.mouseCheckColor : Config.background2Color
                        border.width: 1
                        border.color: root.displayMode === index ? Config.mouseCheckColor : Config.lineColor
                        Text {
                            anchors.centerIn: parent
                            text: modelData
                            color: root.displayMode === index ? "white" : Config.textColor
                            font.pixelSize: 11
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                root.displayMode = index
                                frequencyCanvas.requestPaint()
                            }
                        }
                    }
                }
            }
        }

        Text {
            width: parent.width
            height: 17
            color: Config.textColor
            font.pixelSize: 11
            elide: Text.ElideRight
            text: qsTr("切频 %1  唯一频道 %2  平均间隔 %3 ms")
                  .arg(root.filteredSummary().count)
                  .arg(root.filteredSummary().unique)
                  .arg(root.filteredSummary().averageMs.toFixed(3))
        }

        Item {
            width: parent.width
            height: 164

            Canvas {
                id: frequencyCanvas
                anchors.fill: parent

                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)

                    var left = 42
                    var right = 8
                    var top = 8
                    var bottom = 22
                    var plotWidth = Math.max(1, width - left - right)
                    var plotHeight = Math.max(1, height - top - bottom)
                    var items = root.filteredItems()
                    var count = items.length
                    var minValue = 0
                    var maxValue = 99
                    if (root.displayMode === 1 && count > 0) {
                        minValue = items[0].frequencyMhz
                        maxValue = items[0].frequencyMhz
                        for (var rangeIndex = 1; rangeIndex < items.length; ++rangeIndex) {
                            minValue = Math.min(minValue, items[rangeIndex].frequencyMhz)
                            maxValue = Math.max(maxValue, items[rangeIndex].frequencyMhz)
                        }
                        if (maxValue <= minValue) {
                            minValue -= 0.5
                            maxValue += 0.5
                        }
                    }

                    ctx.lineWidth = 1
                    ctx.strokeStyle = Config.lineColor
                    ctx.fillStyle = Config.textColor
                    ctx.font = "10px sans-serif"
                    for (var grid = 0; grid <= 4; ++grid) {
                        var gy = top + plotHeight * grid / 4
                        ctx.beginPath()
                        ctx.moveTo(left, gy)
                        ctx.lineTo(left + plotWidth, gy)
                        ctx.stroke()
                        var labelValue = maxValue - (maxValue - minValue) * grid / 4
                        var label = root.displayMode === 0
                                    ? Math.round(labelValue).toString()
                                    : labelValue.toFixed(1)
                        ctx.fillText(label, 2, gy + 3)
                    }
                    ctx.fillText("0", left, height - 4)
                    if (count > 1)
                        ctx.fillText((count - 1).toString(), left + plotWidth - 18, height - 4)

                    if (count <= 0)
                        return

                    function pointX(index) {
                        return left + (count <= 1 ? plotWidth / 2 : plotWidth * index / (count - 1))
                    }
                    function pointY(item) {
                        var value = root.displayMode === 0 ? item.channel : item.frequencyMhz
                        if (root.displayMode === 0 && value < 0)
                            value = 0
                        return top + plotHeight * (maxValue - value) / (maxValue - minValue)
                    }

                    ctx.strokeStyle = "#2DBE75"
                    ctx.lineWidth = 1.5
                    ctx.beginPath()
                    for (var index = 0; index < count; ++index) {
                        var item = items[index]
                        var px = pointX(index)
                        var py = pointY(item)
                        if (index === 0)
                            ctx.moveTo(px, py)
                        else
                            ctx.lineTo(px, py)
                    }
                    ctx.stroke()

                    var stride = Math.max(1, Math.floor(count / Math.max(1, plotWidth / 5)))
                    ctx.fillStyle = "#F2A93B"
                    for (index = 0; index < count; index += stride) {
                        item = items[index]
                        px = pointX(index)
                        py = pointY(item)
                        ctx.beginPath()
                        ctx.arc(px, py, 2, 0, Math.PI * 2)
                        ctx.fill()
                    }

                    if (root.hoverIndex >= 0 && root.hoverIndex < count) {
                        item = items[root.hoverIndex]
                        px = pointX(root.hoverIndex)
                        py = pointY(item)
                        ctx.fillStyle = Config.mouseCheckColor
                        ctx.beginPath()
                        ctx.arc(px, py, 4, 0, Math.PI * 2)
                        ctx.fill()
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onPositionChanged: {
                        var items = root.filteredItems()
                        if (items.length <= 0) {
                            root.hoverIndex = -1
                            return
                        }
                        var left = 42
                        var plotWidth = Math.max(1, width - left - 8)
                        var ratio = Math.max(0, Math.min(1, (mouse.x - left) / plotWidth))
                        root.hoverIndex = Math.round(ratio * (items.length - 1))
                        frequencyCanvas.requestPaint()
                    }
                    onExited: {
                        root.hoverIndex = -1
                        frequencyCanvas.requestPaint()
                    }
                }
            }

            Rectangle {
                visible: root.hoverIndex >= 0 && root.hoverIndex < root.filteredItems().length
                width: Math.min(parent.width - 12, hoverText.implicitWidth + 12)
                height: 36
                x: 48
                y: 5
                color: Config.background2Color
                border.width: 1
                border.color: Config.mouseCheckColor
                radius: 3
                Text {
                    id: hoverText
                    anchors.centerIn: parent
                    width: parent.width - 10
                    color: Config.textColor
                    font.pixelSize: 10
                    elide: Text.ElideRight
                    text: {
                        if (!parent.visible)
                            return ""
                        var item = root.filteredItems()[root.hoverIndex]
                        return "#" + item.sequence + "  " + item.timeText + "  " +
                               item.channelText + "  " + item.frequencyText
                    }
                }
            }
        }

        Text {
            width: parent.width
            height: 16
            color: Config.iceBlue
            font.pixelSize: 10
            elide: Text.ElideLeft
            text: root.filteredSequenceText(12)
        }
    }
}
