Attribute VB_Name = "KeImplicito"
' Ke implícito (TIR implícita) — método do modelo da T&F, para qualquer modelo do Comitê Vellus.
' Instale UMA vez na Pasta de Trabalho Pessoal de Macros (PERSONAL.XLSB); ver docs/modelagem/PADRAO_MODELO.md.
'
' Modelos novos (ITUB4 em diante): têm os nomes Ke (fórmula do CAPM), Fair.Price, C.Price e Ke.Impl.
'   A macro troca o Ke por um número, faz Atingir Meta para Fair.Price = C.Price, grava o resultado em
'   Ke.Impl e devolve a fórmula do CAPM ao Ke. O preço-alvo continua sendo o do CAPM.
' Modelo da T&F (sem Ke.Impl): faz o mesmo que a macro original, T.Price = C.Price alterando Ke.

Sub Ke_Seek()
    Dim wb As Workbook, ke As Range, formula As String, temImpl As Boolean
    Set wb = ActiveWorkbook
    Set ke = wb.Names("Ke").RefersToRange
    On Error Resume Next
    temImpl = Not wb.Names("Ke.Impl") Is Nothing
    On Error GoTo Falhou

    Application.ScreenUpdating = False
    If Not temImpl Then
        wb.Names("T.Price").RefersToRange.GoalSeek Goal:=wb.Names("C.Price").RefersToRange.Value, ChangingCell:=ke
        GoTo Fim
    End If

    formula = ke.Formula
    ke.Value = ke.Value
    wb.Names("Fair.Price").RefersToRange.GoalSeek Goal:=wb.Names("C.Price").RefersToRange.Value, ChangingCell:=ke
    wb.Names("Ke.Impl").RefersToRange.Value = ke.Value
    ke.Formula = formula
    GoTo Fim

Falhou:
    If Len(formula) > 0 Then ke.Formula = formula
    MsgBox "Ke_Seek não conseguiu calcular: " & Err.Description, vbExclamation
Fim:
    Application.ScreenUpdating = True
End Sub
