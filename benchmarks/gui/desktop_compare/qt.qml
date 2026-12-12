import QtQuick
import QtQuick.Window

Window {
    id: view
    title: "Frame compare - Qt Quick"
    width: 640
    height: 480
    visible: true
    property int rowOffset: 0
    property bool selected: false

    Column {
        Repeater {
            model: 24
            Rectangle {
                required property int index
                width: view.width
                height: 20
                color: (view.rowOffset + index) % 2 ? "#161e26" : "#22303e"
                Text {
                    x: 48
                    text: "Item " + (view.rowOffset + index)
                    font.family: "Segoe UI"
                    font.pixelSize: 14
                    color: "white"
                }
            }
        }
    }
    Rectangle { width: 16; height: 16; color: view.rowOffset % 2 ? "#ff4000" : "#00b050" }
    Rectangle { x: 20; width: 16; height: 16; color: view.selected ? "#ff4000" : "#00b050" }
    MouseArea {
        anchors.fill: parent
        onWheel: function(wheel) { view.rowOffset = Math.max(0, view.rowOffset + (wheel.angleDelta.y < 0 ? 1 : -1)); }
        onPressed: view.selected = !view.selected
    }
}
