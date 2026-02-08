module complex_errors(
    input clk,
    output [7:0] count  // Missing 'reg'
);
    always @(posedge clk) begin
        count = count + 1  // Missing semicolon, blocking assignment
    end
endmodule
